"""One offline trial. Only structured observations go to the second UART."""
import ctypes
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

inputs = Path('/inputs')
case, seed, image_id = json.loads((inputs/'request').read_text())
result = dict(scenario=case, seed=seed, attempts=1, qualifying=0, status='infrastructure',
              boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
              kernel=platform.release(), python=platform.python_version())


def run(*args):
    result['step'] = args[0]
    return subprocess.check_output(args, text=True, timeout=180).strip()


def disturbance(jf):
    container = 'sq-property-124'

    def read():
        return [e['IndexNumber'] for e in jf.episodes()]

    def state():
        return run('docker', 'inspect', '-f', '{{.State.Running}}/{{.State.Paused}}', container)

    result.update(status='precondition', before=read(), expected=[1, 2, 3, 4],
                  requested_ms=1000, window='after setup')
    if result['before'] != result['expected'] or state() != 'true/false':
        return
    result.update(status='infrastructure')
    paused = case == 'pause'
    start = time.monotonic()
    if paused:
        run('docker', 'pause', container)
    try:
        result['during'] = state()
        t = time.monotonic()
        time.sleep(1)
        result['end_state'] = state()
        result['observed_ms'] = round((time.monotonic()-t)*1000, 2)
    finally:
        if paused:
            run('docker', 'unpause', container)
    result.update(total_ms=round((time.monotonic()-start)*1000, 2), recovered=state(), actual=read())
    if (result['during'] != result['end_state'] or result['during'] !=
            ('true/true' if paused else 'true/false') or result['recovered'] != 'true/false'
            or result['observed_ms'] < 1000):
        result.update(status='precondition')
        return
    result.update(qualifying=1, status='pass' if result['actual']==result['expected'] else 'violation')


def main():
    result.update(node=run('node', '-v'), ffmpeg=run('ffmpeg', '-version').splitlines()[0],
                  docker=run('docker', '--version'), links=sorted(os.listdir('/sys/class/net')))
    if set(result['links']) - {'lo', 'docker0'}:
        raise RuntimeError('unexpected network')
    for p in ['/inputs', '/nix/store']:
        if not os.statvfs(p).f_flag & os.ST_RDONLY:
            raise RuntimeError('writable share')
    result['readonly'] = True
    for p in (inputs/'jelly-tests').iterdir():
        shutil.copy(p, '.')
    for p in inputs.glob('*.tgz'):
        dest = Path('node_modules') / p.stem.replace('+', '/')
        dest.mkdir(parents=True)
        run('tar', 'xzf', str(p), '--strip-components=1', '-C', str(dest))
    ctypes.CDLL('node_modules/@hegeldev/hegel-linux-x64/libhegel-linux-amd64.so')
    result['hegel'] = json.loads(Path('node_modules/@hegeldev/hegel/package.json').read_text())['version']
    run('node', '--input-type=module', '-e', "import '@hegeldev/hegel'")
    run('docker', 'load', '-i', '/inputs/jelly.tar')
    result['loaded_id'] = run('docker', 'image', 'inspect', '-f', '{{.Id}}', 'sq:fixture')
    if result['loaded_id'] != image_id:
        raise ValueError('image mismatch')
    # Docker archives lose RepoDigests. Resolve only the pinned reference to the verified ID.
    os.environ['REF'] = Path('start.sh').read_text().split()[-1]
    os.environ['IMAGE'] = image_id
    run('bash', '-ec', '''docker() {
      [[ "${!#}" == "$REF" ]] || return 1
      command docker "${@:1:$#-1}" "$IMAGE"
    }
    source start.sh''')
    result['step'] = 'setup'
    sys.path.insert(0, os.getcwd())
    from contextlib import redirect_stdout
    with redirect_stdout(sys.stderr):
        from setup import jf, info
    result.update(version=info['Version'], episodes=[x['IndexNumber'] for x in jf.episodes()])
    if result['version'] != '12.4.0' or result['episodes'] != [1,2,3,4] or info['StartupWizardCompleted']:
        result['status'] = 'precondition'
        return
    if case in ('wait', 'pause'):
        disturbance(jf)
        return
    cmd = ['node', 'checks.mjs', str(seed), '24', '^'+case+'$']
    result.update(step='checks', command=cmd, expected='PASS')
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=200)
    log = (p.stdout if p.returncode == 0 else p.stderr).strip()
    if p.returncode == 1 and '\nFAIL ' in log:
        log = 'FAIL ' + log.rsplit('\nFAIL ', 1)[1]
    result.update(exit=p.returncode)
    if p.returncode == 0 and re.fullmatch('PASS '+case+r' [1-9]\d*', log):
        result.update(status='pass', qualifying=1, log=log)
    elif p.returncode == 1 and re.match('FAIL '+case+r' [1-9]\d* Expected values to be strictly deep-equal:', log):
        lines = log.splitlines()
        if '+ actual - expected' not in lines:
            return
        result.update(status='violation', qualifying=1)
        result['log'] = log[:512]


try:
    main()
except BaseException as e:
    result.update(status='infrastructure', error=type(e).__name__)
    if isinstance(e, subprocess.CalledProcessError):
        result['exit'] = e.returncode
    raise
finally:
    print(json.dumps(result), flush=True)
