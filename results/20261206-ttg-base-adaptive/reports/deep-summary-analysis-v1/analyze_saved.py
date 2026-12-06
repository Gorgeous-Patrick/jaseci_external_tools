"""One-pass analysis of the stopped Dec6 Deep90 cell summaries only."""
import csv
import hashlib
import json
from pathlib import Path

INDEX = Path('/dev/shm/ttg-cost-model-accuracy-20261203-conditional-ablation-DEEP-v3/index-final.json')
OUT = Path(__file__).resolve().parent
MODES = ('off', 'base', 'adaptive')
REPEATS = (0, 1, 2)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def main():
    assert not any((OUT / name).exists() for name in ('summary.json', 'case-results.csv', 'RESULTS-zh.md', 'manifest.json'))
    raw_index = INDEX.read_bytes()
    index = json.loads(raw_index)
    assert index['passed'] is True and index['source_after_passed'] is True
    assert index['tunnel_exit'] == 0 and index['cleanup_errors'] == [] and index['guard_error'] is None
    rows = index['rows']
    assert len(rows) == 90 and all(row['passed'] is True for row in rows)

    cells = {}
    summary_refs = []
    catalogs = {}
    counter_totals = {mode: {} for mode in MODES}
    counter_by_cell = []
    role_totals = {mode: {} for mode in MODES}

    # Follow exact summary refs from the stopped index. No guessed paths, SQL,
    # event ledgers, archives, or restore maps are opened.
    for row in rows:
        ref = row['summary']
        path = Path(ref['path'])
        content = path.read_bytes()
        assert sha(content) == ref['sha256']
        data = json.loads(content)
        cell = data['cell']
        assert data['passed'] is True and data['native_and_physical_oracles_passed'] is True
        assert cell['cell_id'] == row['cell_id'] and row['passed'] is True
        assert cell['mode'] in MODES and cell['repeat'] in REPEATS
        workflows = data['workflows']
        assert len(workflows) == 6
        assert sum(w['phase'] == 'cold' for w in workflows) == 1
        assert sum(w['phase'] == 'warmup' for w in workflows) == 2
        evaluations = [w for w in workflows if w['phase'] == 'evaluation']
        assert len(evaluations) == 3
        assert all(len(w['business_requests']) == 3 for w in workflows)
        assert all(r['business_oracle_passed'] is True for w in workflows for r in w['business_requests'])
        point = sum(float(w['total_http_ms']) for w in evaluations) / 3
        identity = (cell['case_id'], cell['repeat'], cell['mode'])
        assert identity not in cells
        scopes = data['mechanism']['scopes']
        assert data['mechanism']['passed'] is True
        request_ids = [r['request_id'] for w in workflows for r in w['business_requests']]
        assert len(request_ids) == len(set(request_ids))
        if cell['mode'] == 'off':
            assert scopes == []
        else:
            assert len(scopes) == len(request_ids)
            assert {scope['request_id'] for scope in scopes} == set(request_ids)
        numeric = {}
        for scope in scopes:
            for key, value in scope.get('counts', {}).items():
                if type(value) in (int, float):
                    numeric[key] = numeric.get(key, 0) + value
        for key, value in numeric.items():
            counter_totals[cell['mode']][key] = counter_totals[cell['mode']].get(key, 0) + value
        counter_by_cell.append(dict(case_id=cell['case_id'], repeat=cell['repeat'], mode=cell['mode'],
                                    native_scopes=len(scopes), actual_scope_counters=numeric))

        catalog = data['catalog']
        catalogs.setdefault(cell['case_id'], set()).add(catalog['sha256'])
        for item in data['request_role_counts']:
            role = item['role']
            bucket = role_totals[cell['mode']].setdefault(role, {'SENT': 0, 'Ready': 0})
            bucket['SENT'] += item['counts'].get('SENT', 0)
            bucket['Ready'] += item['counts'].get('Ready', 0)

        cells[identity] = dict(point=point, evaluations=[float(w['total_http_ms']) for w in evaluations],
                               summary_sha256=ref['sha256'], catalog=catalog, scope_count=len(scopes))
        summary_refs.append(dict(cell_id=cell['cell_id'], path=ref['path'], sha256=ref['sha256']))

    assert len(cells) == 90 and len(catalogs) == 10
    assert all(len(hashes) == 1 for hashes in catalogs.values())
    cases = sorted(catalogs)
    results = []
    for case in cases:
        process = {mode: [cells[(case, repeat, mode)]['point'] for repeat in REPEATS] for mode in MODES}
        means = {mode: sum(process[mode]) / 3 for mode in MODES}
        paired = {
            'base_over_off': [cells[(case, r, 'base')]['point'] / cells[(case, r, 'off')]['point'] for r in REPEATS],
            'adaptive_over_off': [cells[(case, r, 'adaptive')]['point'] / cells[(case, r, 'off')]['point'] for r in REPEATS],
            'adaptive_over_base': [cells[(case, r, 'adaptive')]['point'] / cells[(case, r, 'base')]['point'] for r in REPEATS],
        }
        results.append(dict(case_id=case, process_means_ms=process, mode_mean_ms=means,
            paired_repeat_ratios=paired,
            mean_of_paired_repeat_ratios={key: sum(values) / 3 for key, values in paired.items()},
            base_over_off=means['base'] / means['off'], adaptive_over_off=means['adaptive'] / means['off'],
            adaptive_over_base=means['adaptive'] / means['base'],
            adaptive_base_engineering_flag=means['adaptive'] / means['base'] <= 1.05,
            catalog_sha256=next(iter(catalogs[case]))) )

    overall = {mode: sum(row['mode_mean_ms'][mode] for row in results) / len(results) for mode in MODES}
    overall_ratios = dict(base_over_off=overall['base'] / overall['off'],
                          adaptive_over_off=overall['adaptive'] / overall['off'],
                          adaptive_over_base=overall['adaptive'] / overall['base'])
    if not (len(MODES) == 3 and len(REPEATS) == 3 and len(results) == 10):
        raise AssertionError('Fixed 90-cell design incomplete')

    header = ['case_id', 'Off process means ms [r0,r1,r2]', 'Base process means ms [r0,r1,r2]',
              'Adaptive process means ms [r0,r1,r2]', 'Base/Off paired ratios [r0,r1,r2]',
              'Adaptive/Off paired ratios [r0,r1,r2]', 'Adaptive/Base paired ratios [r0,r1,r2]',
              'Off mean ms', 'Base mean ms', 'Adaptive mean ms', 'Base/Off', 'Adaptive/Off',
              'Adaptive/Base', 'Adaptive/Base <=1.05 engineering flag']
    with (OUT / 'case-results.csv').open('x', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for result in results:
            row = [result['case_id'],
                   json.dumps(result['process_means_ms']['off']),
                   json.dumps(result['process_means_ms']['base']),
                   json.dumps(result['process_means_ms']['adaptive']),
                   json.dumps(result['paired_repeat_ratios']['base_over_off']),
                   json.dumps(result['paired_repeat_ratios']['adaptive_over_off']),
                   json.dumps(result['paired_repeat_ratios']['adaptive_over_base']),
                   result['mode_mean_ms']['off'], result['mode_mean_ms']['base'], result['mode_mean_ms']['adaptive'],
                   result['base_over_off'], result['adaptive_over_off'], result['adaptive_over_base'],
                   result['adaptive_base_engineering_flag']]
            assert len(row) == len(header), (len(row), len(header))
            writer.writerow(row)

    summary = dict(schema='dec6-deep90-summary-only-analysis-v1',
        index=dict(path=str(INDEX), sha256=sha(raw_index)),
        status=dict(index_passed=True, source_after_passed=True, PG_status=3, tunnel_exit=0,
                    cleanup_errors=[], accepted_cells=90, verified_summary_hashes=90,
                    cases=10, repeats_per_case_mode=3, all_business_oracles_passed=True),
        estimand='For each fixed case and mode: average the three evaluation workflow HTTP sums within each fresh process; then arithmetic mean the three process points. Pair ratios by repeat index. Each Deep workflow contains three business HTTP operations. Cold and two warmups are excluded from this primary.',
        mode_order=list(MODES), repeat_order=list(REPEATS), evaluation_workflows_per_process=3,
        overall_equal_case_descriptive_mean_ms=overall, overall_performance_ratios=overall_ratios,
        overall_adaptive_base_engineering_flag=overall_ratios['adaptive_over_base'] <= 1.05,
        engineering_flag='Adaptive/Base <= 1.05 only; an engineering threshold, not equivalence.',
        per_case=results,
        catalog=dict(case_count=10, distinct_catalog_hashes=sum(len(v) for v in catalogs.values()),
          catalog_refs_by_case={case: next(iter(catalogs[case])) for case in cases},
          one_block_per_business_walker_asserted_by_run=True,
          scope='Run-time pre-cell catalog assertion for selected business walkers; catalog JSON contents were not reread in this summary-only pass.'),
        actual_native_scope_counters_by_mode=counter_totals,
        actual_native_scope_counters_by_cell=counter_by_cell,
        request_role_SQL_sent_and_ready_by_mode=role_totals,
        indexed_summary_refs=summary_refs,
        limitations=['Three process repeats per fixed case; not independent fixture draws and no confidence intervals.',
          'Fixed-case arithmetic is descriptive; no pooled-request estimand.',
          'Base/Off and Adaptive/Off are performance comparisons; Adaptive/Base <=1.05 is the separate one-sided engineering flag, not equivalence.',
          'Catalog capability, background job admission/enqueue, job completion, publication, and consumption are distinct. Native counters are copied from actual per-request native scopes; SQL SENT/Ready totals are separate.',
          'Cold and warmup values remain in the bound cell summaries but are excluded from the declared evaluation primary.'])
    summary_path = OUT / 'summary.json'
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + '\n')
    md = ['# Dec6 Deep90：保存摘要分析', '',
      '状态：90/90 cell 通过，90 份 summary 的 SHA-256 均与 index 引用一致；业务 oracle 全部通过；源码闭合检查通过；PostgreSQL 已停止（status 3），tunnel exit 0，无清理错误。', '',
      '主指标：对每个固定 case/mode，先在每个独立启动进程内计算 3 个 evaluation workflow HTTP 总耗时的平均值，再对 3 个进程点取算术平均。每个 workflow 有 3 个业务 HTTP 操作。冷启动和 2 个 warmup 不进入主指标；逐 workflow 数据仍在原始 summary 中。三个重复按编号配对。', '',
      '全10个固定 case 等权描述均值（ms）：'+ '；'.join(f'{m}={overall[m]:.3f}' for m in MODES) + '。性能比值：'+ '；'.join(f'{k}={v:.4f}' for k,v in overall_ratios.items()) + '。', '',
      f"工程检查：全case等权 Adaptive/Base={overall_ratios['adaptive_over_base']:.4f}；阈值≤1.05，结果={'通过' if overall_ratios['adaptive_over_base'] <= 1.05 else '未通过'}。这不是等效性证明。逐case三进程点、三组配对比值和 Adaptive/Base 标记见 CSV。", '',
      '目录结构：运行前对10个 case 的业务 walker 执行了每个恰好1个 SQLBlock 的断言；90份 summary 的 catalog 引用在同一 case 内保持同一 SHA。本次只读 summary，没有重读 catalog JSON 内容。', '',
      '机制计数：summary 中每个真实 native scope 的数值计数按 Off/Base/Adaptive 和 cell 分列；SQL SENT/Ready 另行按请求角色汇总。catalog 能力、作业准入/入队、完成、发布、消费是不同阶段，不能互相替代。Off 没有 native scopes；Base/Adaptive 每个 cell 有6个请求 scopes。', '',
      '范围限制：3个进程重复针对同一固定 fixture，不是独立数据集抽样；不报告置信区间、不把请求当独立样本，也不声称总体等效。Base/Off、Adaptive/Off 是性能比值；Adaptive/Base≤1.05 是单独的工程阈值。']
    (OUT / 'RESULTS-zh.md').write_text('\n'.join(md) + '\n')
    outputs = ['analyze_saved.py', 'case-results.csv', 'summary.json', 'RESULTS-zh.md']
    manifest = dict(passed=True, source_only_analysis=True, inputs=dict(index=dict(path=str(INDEX), sha256=sha(raw_index)),
       summaries=summary_refs), outputs=[dict(path=name, bytes=(OUT/name).stat().st_size,
       sha256=sha((OUT/name).read_bytes())) for name in outputs], total_bytes=sum((OUT/name).stat().st_size for name in outputs),
       raw_sql_read=False, ledger_read=False, archive_or_restore_read=False)
    (OUT / 'manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n')
    all_files=list(OUT.iterdir())
    total=sum(p.stat().st_size for p in all_files if p.is_file())
    assert total <= 2 * 1024 * 1024, total
    print(json.dumps(dict(passed=True, output=str(OUT), bytes=total, files={p.name:p.stat().st_size for p in all_files},
      cells=90, cases=10, summary_hashes_verified=90, means_ms=overall, ratios=overall_ratios,
      adaptive_base_engineering_flag=summary['overall_adaptive_base_engineering_flag'],
      native_counter_keys={k:sorted(v) for k,v in counter_totals.items()}, index_sha256=sha(raw_index)), ensure_ascii=False))

if __name__ == '__main__':
    main()
