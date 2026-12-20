"""Runs entirely inside RewindVM, including Jellyfin and the HTTP client."""
import json
import os
import subprocess
import time
import urllib.request

env = dict(item.split('=', 1) for item in json.load(open('/image-env.json')))
env['HOME'] = '/root'
server = subprocess.Popen(['/jellyfin/jellyfin'], env=env)
try:
    for _ in range(150):
        if server.poll() is not None:
            raise RuntimeError(f'Jellyfin exited {server.returncode}')
        try:
            if urllib.request.urlopen('http://127.0.0.1:8096/health', timeout=3).read() == b'Healthy':
                print('JF health=Healthy')
                break
        except OSError:
            pass
        time.sleep(1)
    else:
        raise TimeoutError('health')
    import setup
    jf = setup.jf
    assert setup.info['Version'] == '12.4.0' and not setup.info['StartupWizardCompleted']
    items = jf.episodes()
    assert [i['IndexNumber'] for i in items] == [1,2,3,4]
    ids = [i['Id'] for i in items]
    assert len(set(ids)) == 4
    print('JF version=12.4.0 episodes=1,2,3,4 fresh=true')

    print('JF fixture=ready')
finally:
    if server.poll() is None:
        server.terminate()
        try:
            server.wait(timeout=12)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
