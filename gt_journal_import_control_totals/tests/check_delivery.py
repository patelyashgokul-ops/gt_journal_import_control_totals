"""Run with Python from the addon root before packaging the customer files."""
import ast
from hashlib import sha256
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

from lxml import etree, html
from PIL import Image


def check(root, archive=None):
    manifest = ast.literal_eval((root / '__manifest__.py').read_text(encoding='utf-8'))
    assert manifest['name'] == 'Journal Import with Control Totals'
    assert manifest['author'] == 'Golok Technology'
    assert manifest['version'] == '20.0.3.0.0'
    assert manifest['installable'] and not manifest['application']
    assert manifest['depends'] == ['account'] and manifest['license'] == 'OPL-1'
    assert manifest['external_dependencies']['python'] == ['openpyxl', 'lxml']
    assert manifest['price'] == 19 and manifest['currency'] == 'USD'
    assert manifest['support'] == 'patelyash.gokul@gmail.com'
    paths = {}
    for row in (root / 'docs/SHA256SUMS').read_text().splitlines():
        digest, name = row.split('  ', 1)
        path = (root / name).resolve()
        assert path.is_relative_to(root) and path.is_file() and name not in paths
        assert not set(path.relative_to(root).parts) & {'.test', '__pycache__', 'tests', '.git'}
        data = path.read_bytes()
        assert sha256(data).hexdigest() == digest, name
        paths[name] = data
        if path.suffix == '.png':
            with Image.open(path) as image:
                image.verify()
        elif path.suffix == '.xml':
            etree.fromstring(data)
        elif path.suffix == '.py':
            compile(data, name, 'exec')
    for name in ['README.md', 'LICENSE', 'COPYRIGHT', *manifest['data'], *manifest['images']]:
        assert name in paths
    page = html.fromstring(paths['static/description/index.html'])
    for src in page.xpath('//img/@src'):
        assert 'static/description/' + src in paths
    links = page.xpath('//a/@href')
    assert links and all(link.startswith('mailto:' + manifest['support']) for link in links)
    contact = 'mailto:' + manifest['support']
    assert contact in links
    demo, = page.xpath('//a[normalize-space(.)="Request a Demo"]/@href')
    assert parse_qs(urlsplit(demo).query) == {'subject': [manifest['name'] + ' - Demo Request']}
    live = urlsplit(manifest['live_test_url'])
    assert (live.scheme, live.netloc, live.path) == ('https', 'mail.google.com', '/mail/')
    assert parse_qs(live.query) == {
        'view': ['cm'], 'fs': ['1'], 'to': [manifest['support']],
        'su': ['Schedule Demo - ' + manifest['name']],
    }
    assert manifest['images'][0] == 'static/description/banner.gif'
    assert page.xpath('//section[1]//img/@src') == ['banner.gif']
    with Image.open(root / manifest['images'][0]) as banner:
        assert banner.format == 'GIF' and banner.is_animated
        assert banner.size == (1280, 640) and banner.info.get('loop') == 0
    assert 'icon.png' in page.xpath('//img/@src')
    if archive:
        with ZipFile(archive) as package:
            assert package.testzip() is None
            assert sorted(package.namelist()) == sorted(root.name + '/' + key for key in paths)
            for key, data in paths.items():
                assert package.read(root.name + '/' + key) == data
        print('Archive', sha256(archive.read_bytes()).hexdigest())
    print('Verified', len(paths), 'files')


if __name__ == '__main__':
    import sys
    check(Path(__file__).resolve().parents[1], Path(sys.argv[1]) if len(sys.argv) > 1 else None)
