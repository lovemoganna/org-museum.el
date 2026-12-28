"""Derive unordered account pairs from explicit account/device samples."""
from collections import defaultdict
from itertools import combinations
import re


ID = r'[A-Z][A-Z0-9]{0,15}'


def expected(data):
    """Account IDs are distinct per device, then pairs are distinct across devices."""
    if not isinstance(data, dict) or data.keys() != {'links'}:
        raise ValueError('共享关系只接受 links')
    links = data['links']
    if not isinstance(links, list) or not 2 <= len(links) <= 16:
        raise ValueError('共享关系需要 2 至 16 条记录')
    users = defaultdict(set)
    for link in links:
        if not isinstance(link, list) or len(link) != 2 or not all(
                isinstance(s, str) and re.fullmatch(ID, s) for s in link):
            raise ValueError('账户和设备须为有效的示例标识')
        account, device = link
        users[device].add(account)
    pairs = {pair for group in users.values() for pair in combinations(sorted(group), 2)}
    return [list(pair) for pair in sorted(pairs)]


def counter(data):
    """Try moving an isolated account to a shared device before other moves."""
    initial = expected(data)
    linked = {account for pair in initial for account in pair}
    links = data['links']
    by_device = defaultdict(set)
    for account, device in links:
        by_device[device].add(account)
    devices = sorted(by_device, key=lambda device: (-len(by_device[device]), device))
    for i in sorted(range(len(links)), key=lambda n: links[n][0] in linked):
        for target in devices:
            if links[i][1] == target:
                continue
            other = {'links': [row.copy() for row in links]}
            other['links'][i][1] = target
            if expected(other) != initial:
                return other
    raise ValueError('现有设备中找不到改变账户对的单条改动')


def extract(section):
    """Accept the explicit ontology grammar only. Leave ambiguous prose for review."""
    lines = [line.strip() for line in section['body'] if line.strip()]
    if not any(line.startswith('- 要回答：') and '共享设备' in line for line in lines):
        return None
    context = '\n'.join([section['title'], *lines])
    if re.search(r'废止|作废|旧版|旧规定|已失效|错误示例|错误演示|不再适用|反例|仅限|同日|时间窗', context):
        raise ValueError('共享设备的规则范围需要复核')
    fields = {}
    for line in lines:
        if not fields and re.fullmatch(r'怀疑账户之间共享设备时，先把共享关系查出来(?:，再讨论证据意味着什么)?。', line):
            continue
        item = re.fullmatch(r'- ([^：]+)：(.+?)。?', line)
        if not item or item[1] in fields:
            raise ValueError('共享关系存在重复字段或额外限制')
        fields[item[1]] = item[2]
    required = {
        '要回答': r'哪些账户共享设备[？?]?',
        '用哪些对象和字段': r'Account\(id\)[;；]\s*Link\(account_id,\s*device_id(?:,\s*observed_at)?\)',
        '按什么规则计算': r'账户与设备\s*(?:N:M|M:N)[;；]\s*去重[;；]\s*共享不等于同人',
        '每行代表': r'无序账户对',
        '别漏掉': r'排除自关联(?:[;；]\s*公共设备降低证据强度)?',
        '拿这组数据测试': r'.+',
        '应得到': r'.+',
    }
    allowed = {**required, '需要查的 Chunk': r'SELF JOIN,\s*DISTINCT,\s*COUNT',
               '状态': r'已设计，未运行验证|已验证'}
    if not required.keys() <= fields.keys() or any(
            key not in allowed or not re.fullmatch(allowed[key], value)
            for key, value in fields.items()):
        raise ValueError('共享账户对的来源、规则或粒度不完整')
    links = []
    for token in re.split(r'[;；]', fields['拿这组数据测试']):
        match = re.fullmatch(fr'({ID})/({ID})(重复)?', token.strip())
        if not match or (match[3] and [match[1], match[2]] not in links):
            raise ValueError('设备记录格式有误或重复标记缺少先前记录')
        links.append([match[1], match[2]])
    data = {'links': links}
    stated = []
    if fields['应得到'] not in ('无', '空集'):
        for token in re.split(r'[,，、;；]', fields['应得到']):
            if not re.fullmatch(fr'{ID}-{ID}', token.strip()):
                raise ValueError('原文账户对格式需复核')
            stated.append(sorted(token.strip().split('-')))
    if sorted(stated) != expected(data):
        raise ValueError('原文答案与共享账户对计算不一致')
    counter(data)
    return dict(kind='shared', question='哪些账户共享设备？只改一条记录，哪些账户对会改变？',
                data=data), lines
