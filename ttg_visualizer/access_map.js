// Recorded data only. All component rendering/state remains in main.jac.
export function initialView() {
  const p = new URLSearchParams(location.search);
  return p.get('app') === 'recipe' || p.get('view') === 'access' ? 'access' : 'legacy';
}
export function validateAccessMap(d) {
  if (d.schema !== 'jac.ttg.access-map' || d.version !== 1 || !d.passed)
    throw new Error('Invalid Access mapping evidence');
  const ids = new Set(d.blocks.map(b => b.id));
  if (ids.size !== d.blocks.length || new Set(d.occurrences.map(a => a.id)).size !== d.occurrences.length)
    throw new Error('Duplicate block or Access ID');
  for (const a of d.occurrences) {
    if (a.source_blocks.concat(a.matched_blocks).some(id => !ids.has(id))) throw new Error('Missing SQLBlock');
    if (d.source_lines[a.line - 1].trim() !== a.code) throw new Error('Access source mismatch');
    if (a.status === 'late' && !a.matches.some(m => m.eligible && m.state === 'future_pending_through_lookup'))
      throw new Error('Late label lacks exact-key pending witness');
    if (a.status === 'uncovered' && (a.matches.length || a.conditional.length))
      throw new Error('Uncovered label contradicts target evidence');
    if (a.status === 'hit' && !a.lookups.some(l => l.hit && l.source?.kind === 'background'))
      throw new Error('Hit lacks background provenance');
  }
  return d;
}
export async function loadAccessMap() {
  const r = await fetch('./data/recipe-access-map.json');
  if (!r.ok) throw new Error(`Cannot load Recipe capture: HTTP ${r.status}`);
  return validateAccessMap(await r.json());
}
const labels = {late:'Late / not ready', uncovered:'Not covered', hit:'Prefetch hit', native_hit:'Native cache hit', unpublished:'Ready, unpublished', conditional:'Conditional target', covered_miss:'Covered, missed'};
export function statusLabel(status) { return labels[status] || status; }
export function formatMs(n) { return n == null ? 'Not observed' : `${n > 0 ? '+' : ''}${n.toFixed(3)} ms`; }
export function accessView(d, walker, siteId, occurrenceId, blockId) {
  const walkers = [...new Set(d.occurrences.map(a => a.walker))];
  const selectedWalker = walkers.includes(walker) ? walker : walkers[0];
  const items = d.occurrences.filter(a => a.walker === selectedWalker);
  const sites = [...new Set(items.map(a => a.line))].sort((a,b)=>a-b).map(line => {
    const xs = items.filter(a => a.line === line);
    const bs = [...new Set(xs.flatMap(a => a.source_blocks))];
    return {id:String(line), line, code:xs[0].code, function:xs[0].function, count:xs.length,
      blocks:bs.join(', ') || 'No observed block',
      hits:xs.filter(a=>a.status==='hit').length, late:xs.filter(a=>a.status==='late').length,
      uncovered:xs.filter(a=>a.status==='uncovered').length};
  });
  const site = sites.find(s => s.id === siteId) || sites[0];
  const occurrences = items.filter(a => a.line === site.line).map((a,i) => ({...a, label:`${a.request} · #${i+1} · ${statusLabel(a.status)}`}));
  const current = occurrences.find(a => a.id === occurrenceId) || occurrences[0];
  const candidates = [...new Set(current.source_blocks.concat(current.matched_blocks))].map(id=>d.blocks.find(b=>b.id===id));
  const block = candidates.find(b=>b.id===blockId) || candidates.find(b=>current.matched_blocks.includes(b.id)) || candidates[0] || null;
  const unique = new Map();
  for (const m of current.matches.filter(m=>!block || m.block===block.id)) {
    if (!unique.has(m.job)) unique.set(m.job, m);
  }
  const witnesses = [...unique.values()].map(m => {
    const batches = m.sql_batches || [];
    const completed = batches.find(b=>b.status==='completed');
    return {job:m.job, block:m.block, submitted:formatMs(m.job_capture_ms),
      sent:formatMs(completed?.send_ms), ready:formatMs(completed?.ready_ms),
      returned:formatMs(m.worker_return_ms), published:formatMs(m.publication_ms),
      label:completed ? completed.ready_ms <= 0 ? 'SQL batch returned before Access; task/publication still pending' : 'SQL batch returned after Access lookup' : 'No completed matching SQL batch',
      fullkey:m.key, provenance:m.basis};
  });
  const context = d.source_lines.slice(Math.max(0,site.line-4),site.line+3).map((text,i)=>({line:Math.max(1,site.line-3)+i,text}));
  return {walkers, selectedWalker, sites, site, occurrences, current, candidates, block, witnesses, context,
    payload:d.jobj.filter(j=>j.walker===selectedWalker),
    total:d.occurrences.length, hits:d.occurrences.filter(a=>a.status==='hit').length,
    late:d.occurrences.filter(a=>a.status==='late').length, uncovered:d.occurrences.filter(a=>a.status==='uncovered').length,
    blockText:block ? `${block.id} · ${block.ability} · region ${block.region} · demand ${block.demand_id}` : 'No observed SQLBlock for this statement',
    bindingText:block ? JSON.stringify({fixed_params:block.fixed_params,slots:block.slots},null,2) : '',
    reason:current.status==='uncovered' ? 'No exact eligible target submitted before this lookup. A source template alone is not invocation coverage.' : current.status==='late' ? 'An exact eligible target existed, but its Future was unfinished both before and after the cache lookup.' : statusLabel(current.status)};
}
