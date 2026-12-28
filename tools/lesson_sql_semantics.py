"""Interpret a closed vocabulary of literal SQL examples. No database or evaluator."""
from fractions import Fraction
import re


# Deliberately recognize complete query shapes, including the final ORDER BY.
# A syntactically similar query with a filter or different column is not equivalent.
_FORMS = {
    'AVG': ('AVG(X)', 'X', '', '将 NULL 和 0 互换，分母和均值各自如何变化？'),
    'WEIGHTED_AVG': ('WEIGHTED_AVG(X,W)', 'X,W', '', '改变一项数值后，加权平均能否跨过阈值？'),
    'SUM': ('SUM(X)', 'X', '', '加入一条 NULL 记录后，总和是否改变？'),
    'COUNT': ('COUNT(*),COUNT(X),COUNT(DISTINCT X)', 'X', '', '再加一行 NULL，三个计数中哪个增加？'),
    'MIN_MAX': ('MIN(X),MAX(X)', 'X', '', '重复一条最小值记录，两个极值是否改变？'),
    'MEDIAN': ('MEDIAN(X)', 'X', '', '重复一个端点后，中位数是否改变？'),
    'RANK': ('X,RANK() OVER(ORDER BY X DESC)', 'X', 'ORDER BY X DESC', '增加最高分的并列行，下一组名次是否跳号？'),
    'DENSE_RANK': ('X,DENSE_RANK() OVER(ORDER BY X DESC)', 'X', 'ORDER BY X DESC', '增加最高分的并列行，下一组名次是否改变？'),
}


def _literal(section):
    blocks = section.get('sql', [])
    if len(blocks) != 1 or not isinstance(blocks[0], str) or len(blocks[0]) > 2048:
        return None
    sql = blocks[0]
    if not sql.isascii() or '--' in sql or '/*' in sql:
        return None
    # Preserve word boundaries, including the space between DISTINCT and X.
    sql = re.sub(r'\s+', ' ', sql.strip().upper()).removesuffix(';').strip()
    sql = re.sub(r'\s*([(),])\s*', r'\1', sql)
    for op, (expr, cols, order, _) in _FORMS.items():
        shape = f'SELECT {expr} FROM (VALUES@) T({cols}) {order}'.strip()
        prefix, suffix = re.sub(r'\s*([(),])\s*', r'\1', shape).split('@')
        if not (sql.startswith(prefix) and sql.endswith(suffix)):
            continue
        values = sql[len(prefix):-len(suffix)]
        cell = r'(?:NULL|-?(?:0|[1-9][0-9]{0,5}))'
        row = r'\(' + (cell + ',' + cell if cols == 'X,W' else cell) + r'\)'
        if not re.fullmatch(row + '(?:,' + row + '){0,15}', values):
            return None
        rows = [[None if x == 'NULL' else int(x) for x in group.split(',')]
                for group in values[1:-1].split('),(')]
        return op, rows
    return None


def describe(section):
    """Return JSON-compatible evidence, rejecting ambiguous or incorrect claims."""
    parsed = _literal(section)
    if not parsed:
        return None
    op, rows = parsed
    expr, cols, order, hypothesis = _FORMS[op]
    values = sorted(row[0] for row in rows if row[0] is not None)
    if not values:
        return None
    total = weight = None
    if op in ('AVG', 'WEIGHTED_AVG'):
        pairs = [[x, 1] for x in values] if op == 'AVG' else rows
        if any(None in row or row[1] < 1 for row in pairs):
            return None
        total, weight = sum(x*w for x,w in pairs), sum(w for x,w in pairs)
        result = Fraction(total, weight)
    elif op == 'COUNT':
        result = f'{len(rows)},{len(values)},{len(set(values))}'
    elif op == 'MIN_MAX':
        result = f'{values[0]},{values[-1]}'
    elif op == 'SUM':
        result = Fraction(sum(values))
    elif op == 'MEDIAN':
        n = len(values)
        result = Fraction(values[(n-1)//2] + values[n//2], 2)
    else:
        if len(values) != len(rows):
            return None
        ranks = {}
        for i, x in enumerate(reversed(values), 1):
            ranks.setdefault(x, i if op == 'RANK' else len(ranks)+1)
        result = '；'.join(f'{x}→{ranks[x]}' for x in reversed(values))

    claims = [line.strip() for line in section['body'] if '应得到' in line]
    match = re.fullmatch(r'-\s*应得到：([^。]+)。?', claims[0]) if len(claims) == 1 else None
    if not match:
        raise ValueError('缺少唯一的 SQL 预期结果')
    answer = match[1].strip()
    if isinstance(result, Fraction):
        correct = bool(re.fullmatch(r'-?[0-9]{1,12}(?:\.[0-9]{1,12})?', answer)) and Fraction(answer) == result
    else:
        correct = answer == result
    if not correct:
        raise ValueError('字面量样本的计算结果与 SQL 原文预期不一致')
    constraints = [order] if order else []
    if op == 'COUNT':
        constraints.append('COUNT(*) 计全部行，另两项只计非空值')
    elif not order:
        constraints.append('忽略 NULL' if op != 'WEIGHTED_AVG' else '正整数权重，样本与权重均非空')
    evidence = dict(operation=op, inputs=rows, dependencies=cols.split(','), expression=expr,
                    constraints=constraints, hypothesis=hypothesis, expected=str(result),
                    source_answer=answer)
    if weight is not None:
        evidence.update(numerator=total, denominator=weight)
    if op == 'AVG':
        evidence['expected'] = [total, weight]
    return evidence


def extract(section):
    parsed = _literal(section)
    if not parsed or parsed[0] not in ('AVG','WEIGHTED_AVG'):
        return None
    evidence = describe(section)
    if evidence is None:
        return None
    if evidence['operation'] == 'AVG':
        values = [row[0] for row in evidence['inputs']]
        if not 2 <= len(values) <= 8 or any(x is not None and not 0 <= x <= 100 for x in values):
            raise ValueError('样本超出均值实验范围')
        return dict(kind='average', question=evidence['hypothesis'], data=dict(values=values)), evidence
    terms = [[f'原第{i}行', value, weight]
             for i, (value, weight) in enumerate(evidence['inputs'], 1)]
    if not 2 <= len(terms) <= 8 or any(not (0 <= v <= 100 and 1 <= w <= 100) for _, v,w in terms):
        raise ValueError('样本超出变量实验的数值、权重或行数范围')
    threshold = max(1, evidence['numerator'] // evidence['denominator'])
    question = f'只修改一个值，加权平均值能达到 {threshold} 吗？'
    return dict(kind='variable', question=question, data=dict(terms=terms, threshold=threshold)), evidence
