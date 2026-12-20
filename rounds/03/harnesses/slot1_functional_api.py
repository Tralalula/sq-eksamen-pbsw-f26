#!/usr/bin/env python3
"""Round 3 functional regression harness for a disposable Jellyfin 12.4.0 server.

Run with Python 3 where --media-dir is writable and visible to Jellyfin at the
same absolute path. --db-path must expose the live SQLite DB and its WAL/SHM;
all database access is read-only. The harness leaves its fixtures in place for
inspection. --restart-cmd is an operator-supplied local shell command; it must
actually stop/restart the instance, not merely schedule a restart. Omit it to
skip cold checks. --check-syntax compiles this file without making any requests.
"""

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid


DEFAULTS = {
    'base-url': 'http://127.0.0.1:8096',
    'db-path': '/config/data/jellyfin.db',
    'media-dir': '/media',
    'out-json': '/tmp/slot1_results.json',
    'admin-user': 'admin',
    'admin-pass': 'AdminPass123!',
    'restart-cmd': '',
}
AUTH = 'MediaBrowser Client="R3Harness", Device="LabVM", DeviceId="r3-vm-1", Version="12.4.0"'
MINUTE = 600_000_000
JSON_MOVIES = dict(recursive=True, includeItemTypes='Movie', enableImages=False,
                   collapseBoxSetItems=False)
ARMS = {
    'EXP-P24': ('A', 'B', 'C-forward', 'C-reverse', 'D'),
    'EXP-P11': ('A', 'B', 'C'),
    'EXP-P07': ('A', 'B', 'C'),
}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def gid(value):
    return uuid.UUID(str(value)).hex if value else None


def ids(items):
    return [gid(item['Id']) for item in items]


def csv(values):
    return ','.join(values)


def norm(column):
    # SQLite EF GUIDs are TEXT; the API can emit compact or hyphenated GUIDs.
    return "lower(replace(" + column + ", '-', ''))"


def same_date(value, expected):
    # Inputs are whole-second UTC. EF SQLite may use a space instead of T and
    # leave off the offset. Compare the second and preserve full values in JSON.
    return isinstance(value, str) and value[:19].replace(' ', 'T') == expected[:19]


def verdict(arm, status, reason):
    arm.update(status=status, reason=reason)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class API:
    def __init__(self, base, token=None, uid=None):
        self.base, self.token, self.uid = base.rstrip('/'), token, uid
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def request(self, method, route, query=None, body=None, expect=(200,)):
        query = {k: str(v).lower() if isinstance(v, bool) else v
                 for k, v in (query or {}).items() if v is not None}
        url = self.base + route + ('?' + urllib.parse.urlencode(query) if query else '')
        data = json.dumps(body).encode('utf-8') if body is not None else None
        headers = {'Accept': 'application/json',
                   'Authorization': f'MediaBrowser Token="{self.token}"' if self.token else AUTH}
        if data is not None:
            headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            response = self.opener.open(request, timeout=25)
        except urllib.request.HTTPError as error:
            response = error
        with response:
            status = response.code
            raw = response.read().decode('utf-8', errors='replace')
        try:
            result = json.loads(raw) if raw else None
        except ValueError:
            result = raw
        if expect is not None and status not in expect:
            # Do not dump response bodies from authentication/setup failures.
            raise RuntimeError(f'{method} {route}: HTTP {status}, expected {expect}')
        return status, result

    def get(self, route, **query):
        return self.request('GET', route, query)[1]

    def post(self, route, body=None, **query):
        return self.request('POST', route, query, body, (204,))[0]

    def login(self, name, password):
        status, data = self.request('POST', '/Users/AuthenticateByName',
                                    body={'Username': name, 'Pw': password}, expect=None)
        if status in (401, 403):
            return False
        require(status == 200, f'Authentication returned HTTP {status}')
        self.token, self.uid = data['AccessToken'], gid(data['User']['Id'])
        return True


class Snapshot:
    def __init__(self, filename):
        self.uri = Path(filename).resolve().as_uri() + '?mode=ro'

    def read(self, *statements):
        db = sqlite3.connect(self.uri, uri=True, timeout=10)
        try:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA query_only=ON')
            db.execute('BEGIN')
            return [[dict(row) for row in db.execute(sql, args)] for sql, args in statements]
        finally:
            db.close()

    def links(self, parent):
        return self.read((f'SELECT SortOrder, {norm("ChildId")} AS ItemId, ChildType '
                          f'FROM LinkedChildren WHERE {norm("ParentId") }=? ORDER BY SortOrder',
                          (parent,)))[0]

    def base_pair(self, pair):
        return (f'SELECT {norm("Id")} AS Id, {norm("PrimaryVersionId")} AS PrimaryVersionId, '
                f'Path, RunTimeTicks FROM BaseItems WHERE {norm("Id")} IN (?,?) ORDER BY 1', pair)

    def progress(self, uid, pair):
        base, rows = self.read(self.base_pair(pair),
                               (f'SELECT {norm("ItemId")} AS ItemId, {norm("UserId")} AS UserId, '
                                'CustomDataKey, Played, PlaybackPositionTicks, LastPlayedDate, PlayCount '
                                f'FROM UserData WHERE {norm("UserId")}=? AND {norm("ItemId")} IN (?,?) '
                                'ORDER BY 1, CustomDataKey', (uid, *pair)))
        return {'BaseItems': base, 'UserData': rows}

    def display_order(self, item):
        rows, = self.read((f'SELECT Data FROM BaseItems WHERE {norm("Id")}=?', (item,)))
        require(len(rows) == 1, 'BoxSet missing from BaseItems')
        data = json.loads(rows[0]['Data'] or '{}')
        return next((v for k, v in data.items() if k.lower() == 'displayorder'), None)


def le(n, size=4):
    return n.to_bytes(size, 'little')


def chunk(tag, payload):
    return tag + le(len(payload)) + payload + (b'\0' if len(payload) % 2 else b'')


def make_avi(path, shade):
    """Ten-minute, 16x16, 1 fps uncompressed BGR AVI; no ffmpeg CLI needed."""
    width, height, frames = 16, 16, 600
    pixels = bytes((shade, 64, 160)) * (width * height)
    size = len(pixels)
    avih = b''.join(le(n) for n in (1_000_000, size, 0, 0x10, frames, 0, 1,
                                    size, width, height, 0, 0, 0, 0))
    strh = (b'vidsDIB ' + le(0) + le(0, 2) * 2
            + b''.join(le(n) for n in (0, 1, 1, 0, frames, size, 0xffffffff, 0))
            + b''.join(le(n, 2) for n in (0, 0, width, height)))
    strf = (le(40) + le(width) + le(height) + le(1, 2) + le(24, 2)
            + le(0) + le(size) + le(0) * 4)
    hdrl = chunk(b'LIST', b'hdrl' + chunk(b'avih', avih)
                 + chunk(b'LIST', b'strl' + chunk(b'strh', strh) + chunk(b'strf', strf)))
    frame = chunk(b'00db', pixels)
    movi = chunk(b'LIST', b'movi' + frame * frames)
    index = b''.join(b'00db' + le(0x10) + le(4 + i * len(frame)) + le(size)
                     for i in range(frames))
    path.write_bytes(chunk(b'RIFF', b'AVI ' + hdrl + movi + chunk(b'idx1', index)))


def poll(label, callback, timeout=240):
    until = time.monotonic() + timeout
    while True:
        result = callback()
        if result:
            return result
        if time.monotonic() >= until:
            raise RuntimeError(f'Timed out waiting for {label}')
        time.sleep(2)


class Run:
    def __init__(self, opt):
        self.opt = opt
        self.tag = uuid.uuid4().hex[:12]
        self.owner = API(opt['base-url'])
        self.editor = API(opt['base-url'])
        self.db = Snapshot(opt['db-path'])
        self.items = {}
        self.cold = []
        self.done = []
        self.report = {'run_id': self.tag, 'server_url': opt['base-url'],
                       'restart': {'status': 'not_run' if opt['restart-cmd'] else 'skipped'},
                       'experiments': {exp: {name: {'status': 'INCONCLUSIVE', 'reason': 'not run'}
                                             for name in names} for exp, names in ARMS.items()}}

    def setup(self):
        opt = self.opt
        anon = API(opt['base-url'])
        public = anon.get('/System/Info/Public')
        self.report['server_version'] = public.get('Version')
        if public.get('StartupWizardCompleted') is False:
            anon.get('/Startup/User')
            anon.post('/Startup/Configuration', {'ServerName': 'Round 3 fixture', 'UICulture': 'en-US',
                                                 'MetadataCountryCode': 'US', 'PreferredMetadataLanguage': 'en'})
            anon.post('/Startup/RemoteAccess', {'EnableRemoteAccess': False})
            # Finishing a partially initialized wizard may require its existing credentials.
            status, _ = anon.request('POST', '/Startup/User', body={'Name': opt['admin-user'],
                                                                   'Password': opt['admin-pass']},
                                     expect=(204, 403))
            if status == 403:
                require(self.owner.login(opt['admin-user'], opt['admin-pass']),
                        'Startup account already has a different password')
            anon.post('/Startup/Complete')
        require(self.owner.login(opt['admin-user'], opt['admin-pass']), 'Admin login failed')
        self.db.read(('SELECT Id FROM BaseItems LIMIT 1', ()))
        root = Path(opt['media-dir']).resolve() / ('slot1-' + self.tag)
        require(',' not in str(root), 'Library path must not contain a comma')
        libraries = {'VisibleLib': ('V1', 'V2', 'V3', 'P', 'Q', 'P2', 'Q2'),
                     'RestrictedLib': ('H1', 'H2')}
        expected = {}
        for lib, labels in libraries.items():
            for label in labels:
                title = f'R3 {self.tag} {label}'
                folder = root / lib / title
                folder.mkdir(parents=True, exist_ok=False)
                path = folder / (title + '.avi')
                make_avi(path, 20 + len(expected) * 20)
                (folder / (title + '.nfo')).write_text(
                    f'<movie><title>{title}</title><runtime>10</runtime></movie>\n', encoding='utf-8')
                expected[str(path)] = label
            self.owner.post('/Library/VirtualFolders', body={'LibraryOptions': {
                'EnableInternetProviders': False, 'EnableRealtimeMonitor': False}},
                name=f'{lib}-{self.tag}', collectionType='movies', paths=str(root / lib),
                refreshLibrary=False)
        self.owner.post('/Library/Refresh')

        def discovered():
            by_path = {row.get('Path'): row for row in self.owner.get('/Items', fields='Path',
                                                                     **JSON_MOVIES)['Items']}
            return ({label: gid(by_path[path]['Id']) for path, label in expected.items()}
                    if all(path in by_path for path in expected) else None)

        self.items = poll('all fixture movies to be indexed', discovered)
        require(len(set(self.items.values())) == len(expected), 'Movie IDs are not distinct')
        folders = {folder['Name']: gid(folder['ItemId']) for folder in self.owner.get('/Library/VirtualFolders')}
        visible, restricted = (folders[f'{lib}-{self.tag}'] for lib in libraries)
        self.report['fixtures'] = {'media_dir': str(root), 'libraries': {'VisibleLib': visible,
                                    'RestrictedLib': restricted}, 'movie_ids_before_merge': self.items,
                                   'owner_user_id': self.owner.uid}
        self.visible = visible

    def setup_editor(self):
        # A separate normal user authenticates for all editor reads and moves.
        self.editor_name = 'slot1-editor-' + self.tag
        self.editor_password = 'Slot1!' + uuid.uuid4().hex
        _, editor = self.owner.request('POST', '/Users/New', body={'Name': self.editor_name,
                                                                  'Password': self.editor_password})
        uid = gid(editor['Id'])
        route = '/Users/' + uid
        policy = self.owner.get(route)['Policy']
        policy.update(IsAdministrator=False, EnableAllFolders=False, EnabledFolders=[self.visible])
        self.owner.post(route + '/Policy', body=policy)
        policy = self.owner.get(route)['Policy']
        require(policy.get('IsAdministrator') is False and policy.get('EnableAllFolders') is False
                and [gid(x) for x in policy.get('EnabledFolders', [])] == [self.visible],
                'Restricted editor policy did not round-trip')
        require(self.editor.login(self.editor_name, self.editor_password), 'Editor login failed')
        require(self.editor.uid == uid, 'Editor identity mismatch')
        self.report['fixtures']['editor_user_id'] = uid
        self.report['fixtures']['editor_policy'] = {k: policy[k] for k in
                                                    ('IsAdministrator', 'EnableAllFolders', 'EnabledFolders')}

    def names(self, *labels):
        return [self.items[name] for name in labels]

    def run_arm(self, experiment, name, setup, collect, evaluate):
        arm = self.report['experiments'][experiment][name]
        try:
            context = setup(arm)
            arm['before_restart'] = collect(context)
            self.cold.append((arm, context, collect))
            self.done.append((arm, context, evaluate))
        except Exception as error:
            verdict(arm, 'INCONCLUSIVE', str(error))

    def playlist(self, name, sequence, shared):
        _, data = self.owner.request('POST', '/Playlists', body={
            'Name': f'Slot1-{self.tag}-{name}', 'Ids': sequence, 'UserId': self.owner.uid,
            'MediaType': 'Video', 'IsPublic': False,
            'Users': [{'UserId': self.editor.uid, 'CanEdit': True}] if shared else [],
        })
        return gid(data['Id'])

    @staticmethod
    def playlist_items(api, pl, **query):
        result = api.get(f'/Playlists/{pl}/Items', enableImages=False, **query)
        return {'ids': ids(result['Items']), 'total': result['TotalRecordCount'],
                'entry_ids': [row.get('PlaylistItemId') for row in result['Items']]}

    def playlist_view(self, pl, shared=True, pages=False):
        view = {'owner': self.playlist_items(self.owner, pl), 'LinkedChildren': self.db.links(pl)}
        if shared:
            view['editor'] = self.playlist_items(self.editor, pl)
        if pages:
            view['owner_pages'] = [self.playlist_items(self.owner, pl, startIndex=i, limit=2)
                                   for i in (0, 2, 4)]
        return view

    def p24(self):
        v1, v2, v3, h1, h2 = self.names('V1', 'V2', 'V3', 'H1', 'H2')
        visible = [v1, v2, v3]
        try:
            self.setup_editor()
        except Exception as error:
            self.report['editor_setup_error'] = str(error)
        partitions = [('A', visible, 0, 1, [v2, v1, v3]),
                      ('B', [v1, h1, v2, v3], 0, 1, [h1, v1, v2, v3]),
                      ('C-forward', [v1, h1, h2, v2, v3], 0, 1, [h1, v1, h2, v2, v3]),
                      ('C-reverse', [v1, h1, v2, v3], 2, 0, [v3, v1, h1, v2, v3])]
        for name, initial, src, dst, predicted_full in partitions:
            expected = visible.copy()
            expected.insert(dst, expected.pop(src))

            def setup(arm):
                require('editor_setup_error' not in self.report, 'Editor fixture failed')
                pl = self.playlist(name, initial, True)
                arm.update(playlist_id=pl, expected_editor=expected, predicted_owner=predicted_full)
                pre = self.playlist_view(pl)
                arm['before_move'] = pre
                require(pre['editor']['ids'] == visible and pre['owner']['ids'] == initial
                        and linked_ids(pre) == initial, 'Playlist precondition mismatch')
                entry = pre['editor']['entry_ids'][src]
                require(gid(entry) == visible[src], 'Unexpected PlaylistItemId')
                route = f'/Playlists/{pl}/Items/{entry}/Move/{dst}'
                status, body = self.editor.request('POST', route, expect=None)
                arm['move'] = {'status': status, 'route': route, 'body': body}
                return pl, initial, expected, predicted_full

            def collect(context):
                return self.playlist_view(context[0])

            def evaluate(arm, context):
                _, initial_ids, expected_editor, predicted_owner = context
                hidden = [i for i in initial_ids if i not in visible]
                states = snapshots(arm)
                arm['predicted_owner_observed'] = all(s['owner']['ids'] == predicted_owner for s in states)
                invariant = all(s['owner']['ids'] == linked_ids(s)
                                and sorted(linked_ids(s)) == sorted(initial_ids)
                                and [i for i in linked_ids(s) if i not in visible] == hidden for s in states)
                require_cold(self, arm)
                if arm['move']['status'] != 204 or not invariant:
                    verdict(arm, 'FAIL', 'Move HTTP status or owner/storage integrity mismatch')
                elif any(s['editor']['ids'] != expected_editor for s in states):
                    verdict(arm, 'FAIL', 'Editor order does not match requested visible move')
                else:
                    verdict(arm, 'DISPROVED' if hidden and expected_editor == [v2, v1, v3] else 'PASS',
                            'Requested visible order and storage invariants hold')

            self.run_arm('EXP-P24', name, setup, collect, evaluate)

        expected_dups = [v1, v1, v2, v1]

        def duplicate(arm):
            pl = self.playlist('D', [], False)
            arm['playlist_id'] = pl
            arm['before_append'] = self.playlist_view(pl, shared=False)
            require(not linked_ids(arm['before_append']) and not arm['before_append']['owner']['ids'],
                    'Duplicate fixture was not empty')
            arm['append_status'], arm['append_body'] = self.owner.request(
                'POST', f'/Playlists/{pl}/Items', {'ids': csv(expected_dups)}, expect=None)
            return pl

        def eval_dups(arm, _):
            require_cold(self, arm)
            ok = arm['append_status'] == 204 and all(
                state['owner']['ids'] == linked_ids(state) == expected_dups
                and state['owner']['total'] == 4
                and [page['ids'] for page in state['owner_pages']] == [expected_dups[:2], expected_dups[2:], []]
                and all(page['total'] == 4 for page in state['owner_pages']) for state in snapshots(arm))
            verdict(arm, 'PASS' if ok else 'FAIL', 'Exact duplicates, page boundaries and link order checked')

        self.run_arm('EXP-P24', 'D', duplicate,
                     lambda pl: self.playlist_view(pl, shared=False, pages=True), eval_dups)

    def p11(self):
        v1, v2, v3, h1 = self.names('V1', 'V2', 'V3', 'H1')
        clean = [v1, v2, v3]

        def collect(box):
            result = self.owner.get('/Items', parentId=box, recursive=False, enableImages=False)
            return {'api_ids': ids(result['Items']), 'api_total': result['TotalRecordCount'],
                    'LinkedChildren': self.db.links(box), 'display_order_db': self.db.display_order(box)}

        for name in ('A', 'B', 'C'):
            def setup(arm):
                _, created = self.owner.request('POST', '/Collections',
                                                {'name': f'BoxDup-{self.tag}-{name}', 'ids': v1})
                box = gid(created['Id'])
                arm['collection_id'] = box
                if self.db.display_order(box) != 'Default':
                    item = self.owner.get(f'/Items/{box}', userId=self.owner.uid)
                    item.update(DisplayOrder='Default')
                    self.owner.post(f'/Items/{box}', body=item)
                pre = collect(box)
                arm['before_add'] = pre
                require(pre['display_order_db'] == 'Default', 'Could not verify persisted DisplayOrder=Default')
                require(pre['api_ids'] == linked_ids(pre) == [v1], 'Collection baseline mismatch')
                route = f'/Collections/{box}/Items'
                calls = {'A': [[v1, v2, v2, v3]], 'B': [[v2], [v2], [v3]], 'C': [clean]}[name]
                arm['mutations'] = []
                for members in calls:
                    status, body = self.owner.request('POST', route, {'ids': csv(members)}, expect=None)
                    arm['mutations'].append({'ids': members, 'status': status, 'body': body})
                if name == 'C':
                    arm['before_delete'] = collect(box)
                    status, body = self.owner.request('DELETE', route, {'ids': h1}, expect=None)
                    arm['mutations'].append({'delete_ids': [h1], 'status': status, 'body': body})
                return box, name

            def evaluate(arm, context):
                _, partition = context
                require_cold(self, arm)
                states = snapshots(arm)
                if partition == 'C':
                    states = [arm['before_delete']] + states
                require(all(s['display_order_db'] == 'Default' for s in states),
                        'DisplayOrder changed; API ordering is not qualified')
                if any(m['status'] != 204 for m in arm['mutations']):
                    verdict(arm, 'FAIL', 'Collection mutation failed'); return
                if partition == 'A':
                    arm['duplicate_trigger_persisted'] = [linked_ids(s) == [v1, v2, v2, v3] for s in states]
                if all(s['api_ids'] == linked_ids(s) == clean for s in states):
                    verdict(arm, 'DISPROVED' if partition == 'A' else 'PASS',
                            'Collection API and stored order both contain exactly one occurrence of each item')
                else:
                    verdict(arm, 'FAIL', 'Unexpected API or stored sequence; inspect ChildId multiplicity separately')

            self.run_arm('EXP-P11', name, setup, lambda context: collect(context[0]), evaluate)

    def merge(self, arm, pair):
        r, = self.db.read(self.db.base_pair(pair))
        require(len(r) == 2 and all(not row['PrimaryVersionId'] for row in r), 'Pair was not independent before merge')
        require(all(9 * MINUTE <= (row['RunTimeTicks'] or 0) <= 11 * MINUTE for row in r),
                'Fixture runtime not close to ten minutes')
        self.owner.post('/Videos/MergeVersions', ids=csv(pair))
        merged, = self.db.read(self.db.base_pair(pair))
        primaries = [row['Id'] for row in merged if row['PrimaryVersionId'] is None]
        require(len(merged) == 2 and len(primaries) == 1, 'Cannot identify merged primary in BaseItems')
        p = primaries[0]
        q = next(i for i in pair if i != p)
        links = self.db.links(p)
        arm['merge'] = {'input_ids': pair, 'P': p, 'Q': q, 'BaseItems': merged, 'primary_links': links}
        require(any(row['Id'] == q and row['PrimaryVersionId'] == p for row in merged)
                and any(link['ItemId'] == q for link in links), 'Version link not corroborated in storage')
        return p, q

    def set_progress(self, arm, item, ticks, played, date):
        payload = {'PlaybackPositionTicks': ticks, 'Played': played, 'LastPlayedDate': date, 'PlayCount': 1}
        _, response = self.owner.request('POST', f'/UserItems/{item}/UserData', body=payload)
        arm.setdefault('writes', []).append({'item': item, 'payload': payload, 'response': response})

    def progress(self, pair):
        p, q = pair
        single = {i: self.owner.get(f'/UserItems/{i}/UserData') for i in pair}
        batch = self.owner.get('/Items', enableUserData=True, **JSON_MOVIES)
        resume = self.owner.get(f'/Users/{self.owner.uid}/Items/Resume', includeItemTypes='Movie',
                                enableUserData=True, enableImages=False, excludeActiveSessions=False)
        select = lambda result: [row for row in result['Items'] if gid(row['Id']) in pair]
        return {'single': single, 'batch': select(batch), 'resume': select(resume),
                'resume_ids_all': ids(resume['Items']), 'resume_total': resume['TotalRecordCount'],
                'resume_membership': {'P': p in ids(resume['Items']), 'Q': q in ids(resume['Items'])},
                'db': self.db.progress(self.owner.uid, pair)}

    def p07(self):
        now = int(time.time())
        t1, t2 = (time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now - delta)) for delta in (120, 60))
        self.report['p07_timestamps'] = {'t1': t1, 't2': t2}
        baseline = self.report['experiments']['EXP-P07']['A']

        def only_p(arm):
            pair = self.merge(arm, self.names('P', 'Q'))
            require(not self.db.progress(self.owner.uid, pair)['UserData'], 'Unexpected initial progress')
            self.set_progress(arm, pair[0], 2 * MINUTE, False, t1)
            return pair

        def baseline_eval(arm, pair):
            p, q = pair
            state = arm['before_restart']
            require(stored_progress(state, p, 2 * MINUTE, False, t1)
                    and not any(row['ItemId'] == q for row in state['db']['UserData']), 'Invalid Only-P row fixture')
            ok = all(dto_state(d, 2 * MINUTE, False, t1) for d in primary_dtos(state, p))
            verdict(arm, 'PASS' if ok else 'FAIL', 'Only-P pre-completion snapshot; same pair advances to arm B')

        self.run_arm('EXP-P07', 'A', only_p, self.progress, baseline_eval)
        # A is a stage, not an independent reload: after Q is written it cannot be re-read as A.
        self.cold[:] = [entry for entry in self.cold if entry[0] is not baseline]

        def complete_q(arm):
            require('before_restart' in baseline, 'Only-P baseline not captured')
            pair = (baseline['merge']['P'], baseline['merge']['Q'])
            require(stored_progress(baseline['before_restart'], pair[0], 2 * MINUTE, False, t1),
                    'Only-P baseline not persisted')
            arm['pair'] = pair
            self.set_progress(arm, pair[1], 0, True, t2)
            return pair

        def completion_eval(arm, pair):
            p, q = pair
            require_cold(self, arm)
            states = snapshots(arm)
            require(all(stored_progress(s, p, 2 * MINUTE, False, t1)
                        and stored_progress(s, q, 0, True, t2) for s in states),
                    'Completed-alternate SQL rows do not match the independent fixture')
            arm['continue_watching_sql_check'] = {
                'baseline': baseline['before_restart']['resume_membership'],
                'observations': [{'api_membership': s['resume_membership'],
                                  'stored_P_rows_with_positive_ticks': sum(
                                      row['ItemId'] == p and row['PlaybackPositionTicks'] > 0
                                      for row in s['db']['UserData'])} for s in states],
                'note': 'Resume endpoint is the membership oracle; raw rows are evidence, not a reimplementation of its query.',
            }
            ok = all(dto_state(d, 0, True, t2) and d.get('PlayedPercentage') is None
                     for s in states for d in primary_dtos(s, p))
            verdict(arm, 'DISPROVED' if ok else 'FAIL',
                    'Single/batch DTO stale-progress hypothesis checked separately from Resume membership')

        self.run_arm('EXP-P07', 'B', complete_q, self.progress, completion_eval)

        def partial_q(arm):
            pair = self.merge(arm, self.names('P2', 'Q2'))
            require(not self.db.progress(self.owner.uid, pair)['UserData'], 'Unexpected initial progress on second pair')
            self.set_progress(arm, pair[0], 2 * MINUTE, False, t1)
            self.set_progress(arm, pair[1], 3 * MINUTE, False, t2)
            return pair

        def partial_eval(arm, pair):
            require_cold(self, arm)
            p, q = pair
            states = snapshots(arm)
            require(all(stored_progress(s, p, 2 * MINUTE, False, t1)
                        and stored_progress(s, q, 3 * MINUTE, False, t2) for s in states),
                    'Partial-alternate SQL fixture mismatch')
            ok = all(dto_state(d, 2 * MINUTE, False, t2) for s in states for d in primary_dtos(s, p))
            verdict(arm, 'PASS' if ok else 'FAIL', 'Primary kept its own offset with newer partial alternate')

        self.run_arm('EXP-P07', 'C', partial_q, self.progress, partial_eval)

    def restart(self):
        command = self.opt['restart-cmd']
        if not command:
            return
        result = self.report['restart']
        try:
            start = time.monotonic()
            completed = subprocess.run(command, shell=True, timeout=180,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            result['returncode'] = completed.returncode
            require(completed.returncode == 0, 'Restart command returned nonzero')
            expected_uid = self.owner.uid

            def ready():
                try:
                    if not self.owner.login(self.opt['admin-user'], self.opt['admin-pass']):
                        return False
                    require(self.owner.uid == expected_uid, 'Admin identity changed across restart')
                    return bool(self.owner.get('/Library/VirtualFolders'))
                except (OSError, RuntimeError):
                    return False

            poll('authenticated Jellyfin after restart', ready, timeout=150)
            result.update(status='command_succeeded_and_api_ready', elapsed_seconds=round(time.monotonic() - start, 2),
                          note='Process turnover relies on the supplied blocking restart command.')
            if self.editor.uid:
                try:
                    uid = self.editor.uid
                    require(self.editor.login(self.editor_name, self.editor_password) and self.editor.uid == uid,
                            'Editor reauthentication failed or identity changed')
                except Exception as error:
                    result['editor_error'] = str(error)
            for arm, context, collect in self.cold:
                try:
                    arm['after_restart'] = collect(context)
                    arm['same_api_and_sql_snapshot_after_restart'] = arm['after_restart'] == arm['before_restart']
                except Exception as error:
                    arm['restart_capture_error'] = str(error)
        except Exception as error:
            result.update(status='error', error=str(error))

    def execute(self):
        try:
            self.setup()
        except Exception as error:
            self.report['setup_error'] = str(error)
            return self.report
        for experiment, function in (('EXP-P24', self.p24), ('EXP-P11', self.p11), ('EXP-P07', self.p07)):
            try:
                function()
            except Exception as error:
                self.report.setdefault('experiment_errors', {})[experiment] = str(error)
        self.restart()
        for arm, context, evaluate in self.done:
            try:
                evaluate(arm, context)
            except Exception as error:
                verdict(arm, 'INCONCLUSIVE', str(error))
        p24 = self.report['experiments']['EXP-P24']
        self.report['control_qualification'] = {
            'EXP-P24': p24['A']['status'] == 'PASS',
            'EXP-P11': all(self.report['experiments']['EXP-P11'][key]['status'] == 'PASS' for key in ('B', 'C')),
            'EXP-P07': all(self.report['experiments']['EXP-P07'][key]['status'] == 'PASS' for key in ('A', 'C')),
        }
        for exp, names in {'EXP-P24': ('B', 'C-forward', 'C-reverse'), 'EXP-P11': ('A',),
                           'EXP-P07': ('B',)}.items():
            if not self.report['control_qualification'][exp]:
                for name in names:
                    arm = self.report['experiments'][exp][name]
                    if arm['status'] != 'INCONCLUSIVE':
                        arm['unqualified_verdict'] = {'status': arm['status'], 'reason': arm['reason']}
                        verdict(arm, 'INCONCLUSIVE', 'Independent control did not pass; observations retained')
        return self.report


def linked_ids(view):
    return [row['ItemId'] for row in view['LinkedChildren']]


def snapshots(arm):
    return [arm[key] for key in ('before_restart', 'after_restart') if key in arm]


def require_cold(run, arm):
    if run.opt['restart-cmd']:
        require('after_restart' in arm, 'Requested restart capture unavailable; see restart diagnostics')


def stored_progress(snapshot, item, ticks, played, date):
    rows = [row for row in snapshot['db']['UserData'] if row['ItemId'] == item]
    return bool(rows) and all(row['PlaybackPositionTicks'] == ticks and row['Played'] == int(played)
                              and same_date(row['LastPlayedDate'], date) for row in rows)


def primary_dtos(state, p):
    batch = [row.get('UserData') for row in state['batch'] if gid(row['Id']) == p]
    require(len(batch) == 1 and isinstance(batch[0], dict) and isinstance(state['single'][p], dict),
            'Primary missing or ambiguous in movie batch or single UserData response')
    return state['single'][p], batch[0]


def dto_state(dto, ticks, played, date):
    return (dto.get('PlaybackPositionTicks', 0) == ticks and dto.get('Played', False) is played
            and same_date(dto.get('LastPlayedDate'), date))


def main(argv):
    if argv == ['--check-syntax']:
        compile(Path(__file__).read_bytes(), __file__, 'exec')
        print('Syntax OK')
        return 0
    if argv in (['--help'], ['-h']):
        print(__doc__.strip())
        print('\nOptions: ' + ' '.join('--' + key + ' ' + repr(value) for key, value in DEFAULTS.items()))
        return 0
    opt = DEFAULTS.copy()
    while argv:
        flag = argv.pop(0)
        key, sep, value = flag.removeprefix('--').partition('=') if flag.startswith('--') else ('', '', '')
        if key not in opt or (not sep and (not argv or argv[0].startswith('--'))):
            print('Invalid or incomplete option; see --help', file=sys.stderr)
            return 2
        opt[key] = value if sep else argv.pop(0)
    parsed = urllib.parse.urlsplit(opt['base-url'])
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
        print('Expected --base-url to be an HTTP(S) server URL without credentials, query, or fragment', file=sys.stderr)
        return 2
    report = Run(opt).execute()
    text = json.dumps(report, indent=2, sort_keys=True) + '\n'
    output = Path(opt['out-json'])
    pending = output.with_name(output.name + '.' + report['run_id'] + '.tmp')
    try:
        pending.write_text(text, encoding='utf-8')
        os.replace(pending, output)
    except OSError as error:
        print(text, end='')
        print(f'Could not write report: {error}', file=sys.stderr)
        return 2
    print(text, end='')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
