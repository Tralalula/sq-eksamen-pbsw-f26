"""Offline repository checks. No target, cloud or model access."""
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
skills = root / '.agents/skills'
for name in ['property-catalogue','hegel','bombadil','nixos-chaos-lab','fault-injection','rewindvm']:
    folder = skills / name
    body = (folder/'SKILL.md').read_text()
    meta = body.split('---',2)[1]
    policy = (folder/'agents/openai.yaml').read_text()
    if not re.search(rf'^name: {name}$', meta, re.M) or not re.search(r'^description: .+', meta, re.M):
        raise SystemExit(f'Invalid skill metadata: {name}')
    if 'disable-model-invocation: true' in meta or 'allow_implicit_invocation: true' not in policy:
        raise SystemExit(f'Implicit invocation disabled: {name}')
    if '$'+name+' ' not in policy:
        raise SystemExit(f'Missing skill prompt: {name}')
    for entry in folder.rglob('*'):
        if entry.is_symlink() and not entry.resolve().is_relative_to(folder):
            raise SystemExit(f'External skill link: {entry}')

for p in root.rglob('*'):
    if not p.is_file() or set(p.relative_to(root).parts) & {'.git','node_modules','.tools','raw','.private','fetched'}:
        continue
    if p.suffix == '.md':
        for link in re.findall(r'\]\(([^)]+)\)',p.read_text()):
            if ':' not in link and not link.startswith('#') and not (p.parent / link.split('#')[0]).exists():
                raise SystemExit(f'Broken link in {p}: {link}')
    if p.suffix == '.md' and skills in p.parents:
        for block in re.findall(r'^```(?:bash|sh)\n(.*?)^```',p.read_text(),re.M|re.S):
            subprocess.run(['bash','-n'],input=block,text=True,check=True)
    if skills not in p.parents:
        continue
    if p.suffix == '.py' or p.name in {'run','remote','probe','compare'}:
        compile(p.read_text(),str(p),'exec')
    if p.suffix == '.sh' or p.name in {'record','bootstrap'}:
        subprocess.run(['bash','-n',str(p)],check=True)
    if p.suffix == '.mjs':
        subprocess.run(['node','--check',str(p)],check=True)
base = skills / 'nixos-chaos-lab/scripts'
for path in (base/'lab/inputs').read_text().splitlines():
    if not (base/path).is_file():
        raise SystemExit(f'Missing lab input {path}')
jf = skills/'rewindvm/examples/jellyfin'
for name in ['flake.nix','flake.lock','lab/rewind/test.py','lab/rewind/record']:
    if not (jf/name).is_file():
        raise SystemExit(f'Missing RewindVM input {name}')
digest = hashlib.sha256((jf/'jelly-tests/setup.py').read_bytes()).hexdigest()
if digest not in (jf/'lab/rewind/record').read_text():
    raise SystemExit('Fixture digest mismatch')
# Smoke-test the actual independent handoff, including the reference routing.
with tempfile.TemporaryDirectory() as tmp:
    packet = Path(tmp)/'researcher'
    subprocess.run([sys.executable, str(root/'tools/discovery.py'), str(packet)],
                   check=True, stdout=subprocess.DEVNULL)
    skill = Path('.agents/skills/property-catalogue')
    refs = skill/'references'
    expected = {Path('AGENTS.md'), Path('SHA256SUMS'), skill/'SKILL.md', skill/'agents/openai.yaml'}
    expected.update(refs/p.name for p in (root/refs).glob('*.md'))
    actual = {p.relative_to(packet) for p in packet.rglob('*') if p.is_file()}
    if actual != expected:
        raise SystemExit(f'Unexpected or missing packet files: {actual ^ expected}')
    for name in expected - {Path('AGENTS.md'), Path('SHA256SUMS')}:
        if (packet/name).read_bytes() != (root/name).read_bytes():
            raise SystemExit(f'Discovery copy differs: {name}')
print('OK: independent discovery packet')
print('OK: six skill policies, document links, script syntax, lab inputs and fixture digest')
