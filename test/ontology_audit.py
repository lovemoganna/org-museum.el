"""Run the M01–M14 review on a local export. Arguments: article URL and source Org path."""
import os
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def audit(url, source):
    here = Path(__file__).resolve().parent
    os.environ['MUSEUM_ONTOLOGY_ORG'] = str(source)
    Path('output').mkdir(exist_ok=True)
    subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', str(here),
                    '-p', 'test_ontology_static.py', '-v'], check=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('MUSEUM_TEST_CHROMIUM') or None)
        plain = browser.new_page(java_script_enabled=False)
        plain.goto(url, wait_until='domcontentloaded')
        org = source.read_text(encoding='utf8')
        for i in range(1, 15):
            key = f'M{i:02}'
            section = org.split('* ' + key + ' ', 1)[1].split('\n* ', 1)[0]
            body = plain.locator('#text-' + key.lower()).inner_text()
            # These two browser tests use fixed fixtures. Refuse to certify a changed
            # sample with the previous test matrix.
            if key == 'M10':
                assert '- 拿这组数据测试：USDT阈值100; E1=99,E2=100,E3=NULL。' in section
                assert '- 应得到：E2命中；E3未知。' in section
            if key == 'M11':
                assert '- 拿这组数据测试：A开启12月1日未结; B同日开启2日结案；观察10日；阈值7天。' in section
                assert '- 应得到：A超时。' in section
            for label in ['拿这组数据测试', '应得到', '状态']:
                field = section.split('- ' + label + '：', 1)[1].splitlines()[0]
                assert field in body, (key, field)
            assert field.startswith('已验证'), key
        browser.close()
    print('PASS M01–M14: sample, answer and status survive without JS', flush=True)
    for name in ('m03_m04', 'm07', 'm08', 'm09', 'm10', 'm11', 'm12_m14'):
        args = [sys.executable, str(here / (name + '_browser.py')), url + '#' + name.split('_')[0]]
        if name in ('m03_m04', 'm09', 'm12_m14'):
            args.append(str(source))
        subprocess.run(args, check=True)


if __name__ == '__main__':
    audit(sys.argv[1].split('#')[0], Path(sys.argv[2]).resolve(strict=True))
