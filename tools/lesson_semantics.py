"""Ground candidate lessons in explicit, bounded statements, never evaluated code."""
import re

import lesson_shared
import lesson_sql_semantics as sql


def balance(lines):
    rule = '期初+期间已入账净变动=期末；费用计入账本'
    if not any(rule in line for line in lines):
        return None
    fields = {}
    for line in lines:
        if not line:
            continue
        item = re.fullmatch(r'- ([^：]+)：(.+?)。?', line)
        if not item:
            if line == '核对期末资金余额，就用期初余额加上期间真实入账的净变动。':
                continue
            raise ValueError('存在未识别的对账前提')
        if item[1] in fields:
            raise ValueError('重复的对账字段')
        fields[item[1]] = item[2]
    if (fields.get('按什么规则计算') != rule or fields.get('每行代表') != '账户×币种×期间'
            or fields.get('别漏掉', '') not in ('', '未入账、重复流水、精度差单独核验')
            or fields.get('要回答') != '期末余额是否可对账'
            or set(fields) - {'按什么规则计算','每行代表','应得到','拿这组数据测试','要回答',
                              '用哪些对象和字段','需要查的 Chunk','状态','别漏掉'}):
        raise ValueError('对账口径或规则不明')
    sample = fields.get('拿这组数据测试','')
    match = re.fullmatch(r'期初(-?\d{1,7})[;；]\s*([^;；]+)[;；]\s*期末(-?\d{1,7})', sample)
    if not match:
        raise ValueError('需要单组完整的期初、已入账流水和期末记录')
    entries = []
    for value in re.split('[,，]', match[2]):
        m = re.fullmatch(r'([+-]\d{1,7})(费用)?', value.strip())
        if not m or (m[2] and int(m[1]) >= 0):
            raise ValueError('需要带正负号的整数量，费用须为负')
        entries.append([m[2] or '流水', int(m[1]), True])
    opening, closing = int(match[1]), int(match[3])
    if (fields.get('应得到') != '差额0' or opening + sum(r[1] for r in entries) != closing
            or not entries or entries[-1][0] != '费用'):
        raise ValueError('对账不平或缺少可单独验证的末笔费用')
    return (dict(kind='balance', question='漏记最后一笔费用，推算的期末余额会高出多少？',
                 data=dict(opening=opening, entries=entries, closing=closing)),
            dict(expression=rule, inputs=sample, constraints=[fields['每行代表']],
                 source_answer=fields['应得到']))


def prose(lines):
    # Require an entire parallel sequence, not isolated uses of 则 or 原则.
    found = []
    for line in lines:
        for sentence in line.split('。'):
            if sentence.replace('原则','').replace('规则','').count('则') < 2:
                continue
            sentence = re.sub(r'^(?:\d+\. |- )', '', sentence.strip())
            clauses = re.split('[，；]', sentence)
            if not 2 <= len(clauses) <= 6 or not all(
                    re.fullmatch(r'[\u4e00-\u9fff]{2,32}则[\u4e00-\u9fff]{2,32}', s)
                    and s.count('则') == 1 and '原则' not in s for s in clauses):
                raise ValueError('条件分支不完整或包含限定语')
            found.append([s.split('则') for s in clauses])
    if not found:
        return None
    if len(found) != 1:
        raise ValueError('不能混用多组判断依据')
    facts, choices = zip(*found[0])
    if len(set(facts)) != len(facts) or len(set(choices)) != len(choices):
        raise ValueError('条件与动作不是一一对应')

    def case(i):
        return dict(facts=[facts[i]], answer=i,
                    evidence=f'原文将「{facts[i]}」与「{choices[i]}」配对。',
                    condition='只复习这段文字中的对应关系，不据此作实际业务决定。')
    return dict(kind='decision', question='根据本节描述，哪项动作与当前条件对应？',
                data=dict(options=list(choices), **case(0)), counter=case(1)), found[0]


def analyze(section):
    """Return an auditable description and, only when supported, a V2 draft."""
    lines = [s.strip() for s in section['body']]
    context = '\n'.join([section['title'], *lines])
    if re.search(r'废止|作废|反例|旧版|旧规定|已失效|错误示范|错误演示|错误示例|不要照做|不再适用|反面教材|错误做法|以下说法不正确', context):
        return None, None
    if section.get('sql'):
        detail = sql.describe(section)
        if not detail:
            return None, None
        result = sql.extract(section)
        source = 'SQL'
    else:
        detail = None
        matches = [(name, result) for name, result in (
            ('公式', balance(lines)), ('本体', lesson_shared.extract(section)), ('正文', prose(lines)))
            if result is not None]
        if not matches:
            return None, None
        if len(matches) != 1:
            raise ValueError('同一节包含多个语义模型')
        source, result = matches[0]
    if not result:
        return dict(source=source, **detail), None
    draft, evidence = result
    variables, dependencies, constraints = {
        'decision': (['条件'], ['条件 → 动作'], ['沿用原文选项']),
        'balance': (['期初','带符号流水','期末记录'], ['推算期末 → 差额'], ['同账户、币种、期间','只含已入账项']),
        'shared': (['账户','设备'], ['设备 → 账户集合 → 无序对'], ['对称去重','排除自关联','共享不等于同人']),
        'average': (['样本值','空值状态'], ['非空值之和','非空行数'], ['全空时均值为 NULL']),
        'variable': (['样本值','权重'], ['加权总和','权重和'], ['正整数权重']),
    }[draft['kind']]
    return dict(source=source, variables=variables, dependencies=dependencies,
                constraints=constraints, hypothesis=draft['question'], evidence=evidence), result
