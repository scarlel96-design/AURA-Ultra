"""Read back frozen R11 evidence. Never authorize trust or product promotion."""
import collections
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

PINS = {
    'r11-candidate-capture.zip': ('704297e765687bb041b0954f76a586be0130ad10ca2debfb290f69e0fe2410c8', 143),
    'r11-gpt-metadata-intake.zip': ('806f8c314857edcbb23c0935c479b13f4386900bd06506bc4fdf36be43e96697', 118),
    'gpt12-r05-original.zip': ('4a55b7091ef98250a0d5cfc1fecb415e10221d81f840bbc4a582ac3ba3eb9598', 63),
}
XML_SHA = '2a4961934ebb93fa9060fb11f438f5a62681a0c08b393f3e728aaa3c7f8bde06'
NS = {'g': 'https://schema.gradle.org/dependency-verification'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def cache_label_matches(data, label):
    if not isinstance(label, str) or not re.fullmatch(r'[0-9a-f]{1,40}', label):
        return False
    digest = hashlib.sha1(data).hexdigest()
    return label in (digest, digest.lstrip('0') or '0')


def strict_json(raw):
    def pairs(items):
        obj = {}
        for key, value in items:
            require(key not in obj, 'Duplicate JSON key')
            obj[key] = value
        return obj
    return json.loads(raw, object_pairs_hook=pairs)


def archive(root, name):
    data = (root / name).read_bytes()
    expected, count = PINS[name]
    require(sha(data) == expected, 'Archive hash: ' + name)
    z = zipfile.ZipFile(io.BytesIO(data))
    require(len(z.namelist()) == len(set(z.namelist())) == count and z.testzip() is None, 'Archive inventory: ' + name)
    return z


def xml_pins(raw):
    require(sha(raw) == XML_SHA, 'Candidate XML hash')
    tree = ET.fromstring(raw)
    require(tree.findtext('g:configuration/g:verify-metadata', namespaces=NS) == 'true', 'Metadata policy')
    require(tree.findtext('g:configuration/g:verify-signatures', namespaces=NS) == 'false', 'Signature policy drift')
    pins = {}
    for c in tree.findall('g:components/g:component', NS):
        coord = ':'.join(c.attrib[k] for k in ('group', 'name', 'version'))
        for a in c.findall('g:artifact', NS):
            key = (coord, a.attrib['name'])
            h, = a.findall('g:sha256', NS)
            require(key not in pins, 'Repeated artifact')
            pins[key] = h.attrib['value']
    require(len(pins) == 359, 'Pin inventory')
    return pins


def trace_review(raw, expected, pins):
    starts, ends, progress = {}, {}, []
    for line in raw.splitlines():
        row = strict_json(line)
        ident = row['id']
        if 'startTime' in row:
            require(ident not in starts, 'Duplicate start')
            starts[ident] = row
        elif 'endTime' in row:
            require(ident not in ends, 'Duplicate end')
            ends[ident] = row
        else:
            progress.append(row)
    require(starts.keys() == ends.keys() and bool(starts), 'Incomplete trace')
    for i, s in starts.items():
        require(s['startTime'] <= ends[i]['endTime'], 'Reversed operation time')
        require('parentId' not in s or s['parentId'] in starts, 'Unknown parent')
    for p in progress:
        i = p['id']
        require(i in starts and starts[i]['startTime'] <= p['time'] <= ends[i]['endTime'], 'Orphan or out-of-range progress')
    prefixes = ('https://dl.google.com/dl/android/maven2/', 'https://repo.maven.apache.org/maven2/')
    positive = collections.defaultdict(list)
    unlisted = set()
    for i, end in ends.items():
        result = end.get('result') or {}
        n = result.get('bytesRead') if isinstance(result, dict) else None
        loc = (starts[i].get('details') or {}).get('location')
        if type(n) is not int or n <= 0 or not isinstance(loc, str):
            continue
        prefix = next((p for p in prefixes if loc.startswith(p)), None)
        require(prefix is not None, 'Unexpected positive resource route')
        parts = loc[len(prefix):].split('/')
        require(len(parts) >= 4, 'Unexpected resource path')
        g, a, v, f = '.'.join(parts[:-3]), *parts[-3:]
        coord = ':'.join((g, a, v))
        if f.endswith(('.asc', '.sha1', '.sha256', '.sha512', '.md5')):
            continue
        if (coord, f) not in pins:
            unlisted.add((coord, f, loc))
        positive[loc].append((i, n))
    require(unlisted == expected, 'Unexpected or missing unlisted resource identities')
    return {'starts': len(starts), 'ends': len(ends), 'progress': len(progress), 'unlisted': len(unlisted)}, positive


def review(root):
    with archive(root, 'r11-candidate-capture.zip') as z, archive(root, 'r11-gpt-metadata-intake.zip') as intake, archive(root, 'gpt12-r05-original.zip') as old:
        r = strict_json(z.read('pre-gate/capture-receipt.json'))
        pins = xml_pins(z.read('pre-gate/verification-metadata.xml'))
        rows = strict_json(intake.read('intake.json'))['rows']
        cache = {x['coordinate']: x for x in r['metadata_cache']}
        require(len(rows) == len(cache) == 30 and len({x['coordinate'] for x in rows}) == 30, 'Coordinate inventory')
        expected = {(x['coordinate'], x['pom']['file'], x['pom']['url']) for x in rows}
        t = strict_json(z.read('write-locks-trace-summary.json'))
        trace, = t['traces']
        raw = gzip.decompress(z.read(trace['raw_artifact']))
        require(len(raw) == trace['bytes'] and sha(raw) == trace['sha256'], 'Raw trace hash')
        counts, positive = trace_review(raw, expected, pins)
        require(counts['starts'] == trace['operations'] and counts['progress'] == trace['progress'], 'Trace count mismatch')
        require(not t['verification_identities'], 'Actual verification denial')
        results = []
        cache_paths = set()
        for row in rows:
            coord = row['coordinate']
            item = {'coordinate': coord, 'publisher_trust': 'UNREVIEWED', 'effective_source': 'NOT_ESTABLISHED'}
            for kind in ('pom', 'module'):
                record = row[kind]
                name = record['file']
                body = intake.read(coord.replace(':', '__') + '/' + name)
                require(record['sha256'] == sha(body) and record['bytes'] == len(body), 'Official receipt mismatch')
                require(record['url'] in positive and any(n == len(body) for _, n in positive[record['url']]), 'Missing matching trace read')
                entry = cache[coord][kind]
                copy, = entry['copies']
                label = copy['cache_sha1_directory']
                path = 'pre-gate/cache/' + coord.replace(':', '__') + '/' + label + '/' + name
                data = z.read(path)
                cache_paths.add(path)
                require(cache_label_matches(data, label), 'Invalid SHA1 cache label')
                require(data == body and copy['sha256'] == sha(data) and copy['bytes'] == len(data), 'Cache bytes differ')
                require((pins.get((coord, name)) == sha(data)) if kind == 'module' else (coord, name) not in pins, 'Candidate membership mismatch')
                item[kind] = {'sha256': sha(data), 'bytes': len(data), 'cache_label': label, 'label_was_false': not copy['sha1_directory_match']}
            require(b'do_not_remove: published-with-gradle-metadata' in intake.read(coord.replace(':', '__') + '/' + row['pom']['file']), 'Missing redirect marker')
            results.append(item)
        require(cache_paths == {n for n in z.namelist() if n.startswith('pre-gate/cache/')}, 'Unexpected cached copy')
        apks = []
        for path, rec in sorted(r['apks'].items()):
            data = z.read('pre-gate/apks/' + path)
            prior = old.read('apks/' + path.split('/outputs/apk/')[1])
            require(sha(data) == rec['sha256'] and len(data) == rec['bytes'], 'APK receipt')
            with zipfile.ZipFile(io.BytesIO(data)) as a, zipfile.ZipFile(io.BytesIO(prior)) as b:
                require(a.testzip() is None and len(a.namelist()) == len(set(a.namelist())), 'APK CRC or duplicate entry')
                require(set(a.namelist()) == set(b.namelist()) and all(a.read(n) == b.read(n) for n in a.namelist()), 'APK payload changed')
                require(not any(n.lower().endswith(('.dex', '.class', '.so', '.jar', '.kotlin_module', '.kotlin_builtins')) or n.lower().startswith(('lib/', 'kotlin/')) for n in a.namelist()), 'Unexpected executable payload')
                apks.append({'path': path, 'entries': len(a.namelist()), 'payload_equal': True, 'whole_file_equal': data == prior})
        require(len(apks) == 8, 'APK count')
        lint = {}
        for name in sorted(r['lint']):
            data = z.read('pre-gate/lint/' + name)
            require(sha(data) == r['lint'][name]['sha256'], 'Lint hash')
            if name.endswith('.xml'):
                lint[name] = dict(collections.Counter(x.attrib['severity'] for x in ET.fromstring(data).findall('issue')))
        require(len(lint) == 8 and all(v == {'Warning': 5} for v in lint.values()), 'Lint findings changed')
        return {'scope': 'PINNED_ARCHIVE_READBACK_ONLY', 'trace': counts, 'rows': results,
                'corrected_cache_labels': sum(x[k]['label_was_false'] for x in results for k in ('pom', 'module')),
                'apks': apks, 'lint': lint, 'byte_reconciliation': 'PASS',
                'publisher_trust': 'OPEN', 'effective_metadata_source': 'OPEN',
                'original_audit_gate': 'BLOCKED', 'promotion': 'NOT_AUTHORIZED'}


if __name__ == '__main__':
    root = Path(sys.argv[1])
    output = Path(sys.argv[2])
    output.write_text(json.dumps(review(root), indent=2, sort_keys=True) + '\n', encoding='utf-8')
