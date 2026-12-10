import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from './api';
import { interiorPoint, pointInPolygon, round2, slugify } from './geometry';
import PlanView from './components/PlanView';
import RoomPanel from './components/RoomPanel';
import StandardPanel from './components/StandardPanel';
import CatalogPanel from './components/CatalogPanel';
import LampsPanel from './components/LampsPanel';
import CostPanel from './components/CostPanel';
import ResultsPanel from './components/ResultsPanel';
import CircuitPanel from './components/CircuitPanel';
import SummaryPage from './components/SummaryPage';

// Nilai awal jam pakai dan hari per bulan dibaca dari backend/data/config.json; 0 hanya pengisi sebelum data termuat (layar belum tampil).
const emptyDesign = (config) => ({
  version: 1,
  name: 'Proyek baru',
  room: { polygon_m: [], ceiling_height_m: 3, work_plane_height_m: 0.75, type_id: null },
  standard_id: 'sni_6197_2020',
  lamps: [],
  params: {}, // kosong = backend memakai asumsi dari config.json
  cost: { tariff_id: null, rp_per_kwh: null, hours_per_day: config?.cost.hours_per_day ?? 0, days_per_month: config?.cost.days_per_month ?? 0 },
  circuits: [],
});

/** Isi bawaan untuk desain yang dibuka dari berkas lama supaya semua panel punya nilai. */
const withDefaults = (d, config) => {
  const e = emptyDesign(config);
  return {
    ...e, ...d,
    room: { ...e.room, ...d.room },
    params: {}, // asumsi tersimpan di berkas lama diabaikan supaya perubahan config.json berlaku di semua desain
    cost: { ...e.cost, ...d.cost },
    lamps: d.lamps || [],
    // berkas lama menyimpan satu susunan untuk semua sirkuit; salin ke tiap sirkuit
    circuits: (d.circuits || []).map((c) => ({ wiring_type: d.wiring_type ?? 'parallel', ...c })),
  };
};

/** Desain dikirim ke backend apa adanya. Satu-satunya penyesuaian: standar tanpa jenis ruangan dianggap belum dipilih. */
export const payloadOf = (d) => ({ ...d, standard_id: d.room.type_id ? d.standard_id : null });

export default function App() {
  const [design, setDesign] = useState(emptyDesign);
  const [analysis, setAnalysis] = useState(null);
  const [analysisError, setAnalysisError] = useState('');
  const [busy, setBusy] = useState(false);
  const [lampRows, setLampRows] = useState([]);
  const [standards, setStandards] = useState([]);
  const [tariffs, setTariffs] = useState(null);
  const [config, setConfig] = useState(null);
  const [bootError, setBootError] = useState('');
  const [selectedLamp, setSelectedLamp] = useState(null);
  const [selectedCatalog, setSelectedCatalog] = useState(null);
  const [suggestionIds, setSuggestionIds] = useState([]);
  const [catalogKey, setCatalogKey] = useState(0);
  const [manualTarget, setManualTarget] = useState(null);
  const [suggesting, setSuggesting] = useState(false);
  const [notice, setNotice] = useState(null);
  const [openList, setOpenList] = useState(null);
  const [view, setView] = useState('bench');
  const [pdfBusy, setPdfBusy] = useState(false);

  const notify = useCallback((message, kind = 'warn') => setNotice({ message, kind, at: Date.now() }), []);
  useEffect(() => {
    if (!notice) return undefined;
    const t = setTimeout(() => setNotice(null), 9000);
    return () => clearTimeout(t);
  }, [notice]);

  // ---- data rujukan ----------------------------------------------------------------------------------
  const loadCatalog = useCallback(async () => {
    const r = await api.lamps();
    setLampRows(r.lamps);
  }, []);
  useEffect(() => {
    (async () => {
      try {
        const [, s, t, cfg] = await Promise.all([loadCatalog(), api.standards(), api.tariffs(), api.config()]);
        setStandards(s.standards);
        setTariffs(t);
        setConfig(cfg);
        setDesign(emptyDesign(cfg)); // layar belum tampil sebelum ini, jadi belum ada suntingan yang tertimpa
      } catch (e) {
        setBootError(e.message);
      }
    })();
  }, [loadCatalog]);
  const catalog = useMemo(() => Object.fromEntries(lampRows.map((l) => [l.id, l])), [lampRows]);
  const roomStd = useMemo(
    () => standards.find((s) => s.id === design.standard_id)?.rooms.find((r) => r.id === design.room.type_id) ?? null,
    [standards, design.standard_id, design.room.type_id],
  );

  // ---- analisis otomatis tiap perubahan (tertunda 120 ms; permintaan lama dibatalkan) -----------------------
  useEffect(() => {
    if (design.room.polygon_m.length < 3) { setAnalysis(null); setAnalysisError(''); return undefined; }
    const ctrl = new AbortController();
    const t = setTimeout(async () => {
      setBusy(true);
      try {
        const r = await api.analyze(payloadOf(design), ctrl.signal);
        setAnalysis(r);
        setAnalysisError('');
      } catch (e) {
        if (e.name === 'AbortError') return;
        setAnalysis(null);
        setAnalysisError(e.message);
      } finally {
        if (!ctrl.signal.aborted) setBusy(false);
      }
    }, 120);
    return () => { clearTimeout(t); ctrl.abort(); };
  }, [design]);

  // ---- perubahan desain --------------------------------------------------------------------------------
  const patch = (p) => setDesign((d) => ({ ...d, ...p }));
  const setRoom = (p) => setDesign((d) => ({ ...d, room: { ...d.room, ...p } }));

  const lampsOutside = (poly, lamps) => lamps.map((l, i) => [l, i]).filter(([l]) => !pointInPolygon(l.x_m, l.y_m, poly)).map(([, i]) => i + 1);
  const setPolygon = (poly) => {
    const out = lampsOutside(poly, design.lamps);
    if (out.length) {
      notify(`Perubahan bentuk ditolak: lampu ${out.join(', ')} akan berada di luar denah. Geser atau hapus lampu itu dulu.`);
      return;
    }
    setRoom({ polygon_m: poly });
  };
  const makeRect = (l, w) => {
    if (!(l > 0) || !(w > 0)) { notify('Panjang dan lebar harus lebih besar dari 0.'); return; }
    setPolygon([[0, 0], [l, 0], [l, w], [0, w]]);
  };

  const freeSpot = (poly, lamps) => {
    const base = interiorPoint(poly);
    if (!base) return null;
    let [x, y] = base;
    for (let k = 0; k < 40; k++) {
      const taken = lamps.some((l) => Math.hypot(l.x_m - x, l.y_m - y) < 0.25);
      if (!taken && pointInPolygon(x, y, poly)) return [round2(x), round2(y)];
      x = base[0] + 0.5 * ((k + 1) % 8) - 1.75;
      y = base[1] + 0.5 * Math.floor((k + 1) / 8) - 0.5;
    }
    return base;
  };
  const addLamp = (id, x, y) => {
    const poly = design.room.polygon_m;
    if (poly.length < 3) { notify('Gambar denah dulu sebelum menempatkan lampu.'); return; }
    let pos = [x, y];
    if (x === undefined) pos = freeSpot(poly, design.lamps);
    else if (!pointInPolygon(x, y, poly)) { notify(`Lampu di posisi (${x}; ${y}) m berada di luar denah dan ditolak.`); return; }
    if (!pos) { notify('Tidak ada tempat kosong di dalam denah untuk lampu baru.'); return; }
    setDesign((d) => ({ ...d, lamps: [...d.lamps, { catalog_id: id, x_m: pos[0], y_m: pos[1], dim_level: 1.0 }] }));
    setSelectedLamp(design.lamps.length);
  };
  const updateLamp = (i, p) => setDesign((d) => ({ ...d, lamps: d.lamps.map((l, k) => (k === i ? { ...l, ...p } : l)) }));
  const removeLamp = (i) => {
    setDesign((d) => ({
      ...d,
      lamps: d.lamps.filter((_, k) => k !== i),
      // nomor lampu di sirkuit bergeser mengikuti penghapusan
      circuits: d.circuits.map((c) => ({ ...c, lamp_indices: c.lamp_indices.filter((k) => k !== i).map((k) => (k > i ? k - 1 : k)) })),
    }));
    setSelectedLamp(null);
  };
  const dimAll = (level) => setDesign((d) => ({ ...d, lamps: d.lamps.map((l) => (catalog[l.catalog_id]?.dimmable === true ? { ...l, dim_level: level } : l)) }));

  const onStandard = (id) => {
    patch({ standard_id: id });
  };

  const suggest = async () => {
    setSuggesting(true);
    try {
      const selectedTypes = suggestionIds.length ? suggestionIds : selectedCatalog ? [selectedCatalog] : [];
      const body = { room: design.room, standard_id: design.room.type_id ? design.standard_id : null, catalog_ids: selectedTypes, params: design.params };
      if (roomStd && roomStd.lux_min === null && manualTarget) body.target_lux = manualTarget;
      if (!design.room.type_id && manualTarget) body.target_lux = manualTarget;
      const s = await api.suggest(body);
      setDesign((d) => ({ ...d, lamps: s.lamps, circuits: d.circuits.map((c) => ({ ...c, lamp_indices: [] })) }));
      setSelectedLamp(null);
      const counts = s.lamp_counts.map((item) => `${item.catalog_id}: ${item.count}`).join(', ');
      const lpdText = roomStd?.lpd_max_w_m2 != null
        ? `daya ${new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 }).format(s.lpd_w_m2)} dari batas ${roomStd.lpd_max_w_m2} W/m²`
        : `${new Intl.NumberFormat('id-ID', { maximumFractionDigits: 2 }).format(s.lpd_w_m2)} W/m²`;
      const criText = roomStd?.cri_min != null
        ? `CRI minimal ${s.cri_min_used} (batas ${roomStd.cri_min})`
        : `CRI lampu terpilih ${s.cri_min_used == null ? 'belum tersedia' : `minimal ${s.cri_min_used}`}`;
      notify(`Saran memakai ${counts}. Lux rata-rata ${new Intl.NumberFormat('id-ID', { maximumFractionDigits: 1 }).format(s.avg_lux_final)} (target ${s.target_lux} lux dari ${s.target_source}); ${lpdText}; ${criText}. Posisi lampu mengikuti denah dan tetap bisa digeser. Sirkuit lama dikosongkan karena nomor lampu berubah.`, 'ok');
    } catch (e) {
      notify(e.message);
    } finally {
      setSuggesting(false);
    }
  };

  // ---- ekspor PDF: dibuat di backend dari desain yang sama dengan layar -------------------------------
  const exportPdf = async () => {
    setPdfBusy(true);
    try {
      const blob = await api.pdf(payloadOf(design));
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${slugify(design.name)}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
      notify(`PDF ${slugify(design.name)}.pdf diunduh.`, 'ok');
    } catch (e) {
      notify(`Gagal membuat PDF: ${e.message}`);
    } finally {
      setPdfBusy(false);
    }
  };

  // ---- simpan dan buka ----------------------------------------------------------------------------------
  const save = async () => {
    const id = slugify(design.name);
    try {
      await api.saveDesign(id, payloadOf(design));
      notify(`Desain tersimpan sebagai ${id}.json di folder backend/designs.`, 'ok');
    } catch (e) {
      notify(`Gagal menyimpan: ${e.message}`);
    }
  };
  const openDialog = async () => {
    try { setOpenList((await api.designs()).designs); } catch (e) { notify(e.message); }
  };
  const openDesign = async (id) => {
    try {
      const d = await api.getDesign(id);
      setDesign(withDefaults(d, config));
      setSelectedLamp(null);
      setOpenList(null);
      notify(`Desain ${id} dibuka.`, 'ok');
    } catch (e) {
      notify(e.message);
    }
  };
  const newDesign = () => {
    setDesign(emptyDesign(config));
    setSelectedLamp(null);
    setManualTarget(null);
    notify('Proyek baru dimulai.', 'ok');
  };

  if (bootError) {
    return <main className="boot-error"><h1>Simulasi Pencahayaan</h1><p role="alert">{bootError}</p></main>;
  }
  if (!standards.length || !tariffs || !config) return <main className="boot-error"><h1>Simulasi Pencahayaan</h1><p>Memuat data…</p></main>;

  const poly = design.room.polygon_m;
  const targetLux = roomStd?.lux_min ?? null;

  return (
    <div className="app">
      <header className="topbar">
        <h1>Simulasi <span>Pencahayaan</span></h1>
        <label className="projname">Nama proyek
          <input value={design.name} onChange={(e) => patch({ name: e.target.value })} maxLength={80} />
        </label>
        <div className="top-actions">
          <button type="button" className="btn" onClick={newDesign}>Baru</button>
          <button type="button" className="btn" onClick={openDialog}>Buka</button>
          <button type="button" className="btn primary" onClick={save}>Simpan</button>
          <button type="button" className="btn" onClick={() => setView(view === 'bench' ? 'summary' : 'bench')}>{view === 'bench' ? 'Ringkasan' : 'Perancangan'}</button>
          <button type="button" className="btn" onClick={exportPdf} disabled={!analysis || pdfBusy}>{pdfBusy ? 'Menyusun PDF…' : 'Ekspor PDF'}</button>
        </div>
        <p className="disclaimer-chip" role="note">Estimasi desain, bukan sertifikasi</p>
      </header>

      {notice && (
        <div className={`notice ${notice.kind}`} role="status">
          <span>{notice.message}</span>
          <button type="button" className="icon" aria-label="Tutup pesan" onClick={() => setNotice(null)}>×</button>
        </div>
      )}

      {view === 'summary' && (
        <main className="summary-wrap">
          <SummaryPage name={design.name} analysis={analysis} error={analysisError} onBack={() => setView('bench')} onPdf={exportPdf} pdfBusy={pdfBusy} />
        </main>
      )}

      <main className="workbench" hidden={view !== 'bench'}>
        <aside className="rail" aria-label="Langkah perancangan">
          <details open className="step"><summary><i>1</i>Denah ruangan</summary>
            <RoomPanel design={design} analysis={analysis} onRoom={setRoom} onPolygon={setPolygon} onRect={makeRect} notify={notify} />
          </details>
          <details open className="step"><summary><i>2</i>Standar dan jenis ruangan</summary>
            <StandardPanel standards={standards} design={design} roomStd={roomStd} manualTarget={manualTarget} onManualTarget={setManualTarget}
              onStandard={onStandard} onType={(t) => setRoom({ type_id: t })} />
          </details>
          <details open className="step"><summary><i>3</i>Pilih lampu</summary>
            <CatalogPanel selectedId={selectedCatalog} onSelect={setSelectedCatalog} onAdd={(id) => addLamp(id)} onSuggest={suggest} suggesting={suggesting}
              suggestionIds={suggestionIds} onSuggestionTypes={(id, checked) => setSuggestionIds((ids) => checked ? [...ids, id] : ids.filter((value) => value !== id))}
              roomStd={roomStd} refreshKey={catalogKey} canPlace={poly.length >= 3} notify={notify}
              onCatalogChanged={() => { setCatalogKey((k) => k + 1); loadCatalog(); }} />
          </details>
          <details open className="step"><summary><i>4</i>Lampu terpasang dan redup</summary>
            <LampsPanel lamps={design.lamps} analysis={analysis} catalog={catalog} selected={selectedLamp} onSelect={setSelectedLamp} poly={poly} notify={notify}
              onMove={(i, x, y) => updateLamp(i, { x_m: x, y_m: y })} onDim={(i, v) => updateLamp(i, { dim_level: v })} onDimAll={dimAll}
              onRemove={removeLamp} onClear={() => setDesign((d) => ({ ...d, lamps: [], circuits: d.circuits.map((c) => ({ ...c, lamp_indices: [] })) }))} />
          </details>
          <details open className="step"><summary><i>5</i>Biaya listrik</summary>
            <CostPanel cost={design.cost} tariffs={tariffs} onCost={(p) => setDesign((d) => ({ ...d, cost: { ...d.cost, ...p } }))} />
          </details>
          <details open className="step"><summary><i>6</i>Sirkuit dan kabel</summary>
            <CircuitPanel circuits={design.circuits} lampCount={design.lamps.length} analysis={analysis} catalog={catalog} cableSizes={config.cable_sizes_mm2} onCircuits={(c) => patch({ circuits: c })} />
          </details>
        </aside>

        <div className="stage">
          <PlanView poly={poly} lamps={design.lamps} analysis={analysis} selected={selectedLamp} onSelect={setSelectedLamp}
            onPolygon={setPolygon} onLampMove={(i, x, y) => updateLamp(i, { x_m: x, y_m: y })} onLampRemove={removeLamp}
            onLampDrop={(id, x, y) => addLamp(id, x, y)} notify={notify} targetLux={targetLux} />
          {analysisError && <p className="field-error stage-error" role="alert">{analysisError}</p>}
        </div>

        <aside className="titleblock" aria-label="Hasil perhitungan">
          <ResultsPanel analysis={analysis} error={analysisError} busy={busy} />
        </aside>
      </main>

      {openList && (
        <div className="modal-back" onClick={() => setOpenList(null)}>
          <div className="modal" role="dialog" aria-modal="true" aria-label="Buka desain" onClick={(e) => e.stopPropagation()}>
            <h2>Buka desain tersimpan</h2>
            {openList.length === 0 ? <p className="help">Belum ada desain tersimpan.</p> : (
              <ul>{openList.map((d) => (
                <li key={d.id}><button type="button" className="btn" onClick={() => openDesign(d.id)}>{d.name || d.id}</button>
                  <small>{d.lamp_count ?? 0} lampu · {d.updated_at.slice(0, 16).replace('T', ' ')}</small></li>
              ))}</ul>
            )}
            <button type="button" className="btn" onClick={() => setOpenList(null)}>Tutup</button>
          </div>
        </div>
      )}
    </div>
  );
}
