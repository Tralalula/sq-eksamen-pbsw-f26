"""Export only the independent discovery materials to a new directory."""
from argparse import ArgumentParser
from pathlib import Path
import hashlib
import re
import shutil

parser = ArgumentParser(description=__doc__)
parser.add_argument('destination', type=Path)
args = parser.parse_args()
root = Path(__file__).resolve().parents[1]
src = root / '.agents/skills/property-catalogue'
out = args.destination.resolve()
if out.is_relative_to(root):
    parser.error('Choose an empty workspace outside the campaign repository.')
prompt = (root/'PROTOCOL.md').read_text().split('## Independent discovery prompt\n',1)[1].split('\n## ',1)[0].strip()
# Only export the topic guides routed directly from the skill. Ignore unrelated files.
topics = sorted(set(re.findall(r'\]\((references/[a-z0-9-]+\.md)\)', (src/'SKILL.md').read_text())))
if 'references/worksheet.md' not in topics:
    parser.error('Skill must link to the discovery worksheet.')
packet = ['SKILL.md', 'agents/openai.yaml', *topics]
for relative in packet:
    item = src/relative
    if not item.is_file() or item.resolve() != item:
        parser.error(f'Missing or indirect discovery file: {relative}')
out.mkdir(parents=True,exist_ok=False)
for relative in packet:
    dest = out/'.agents/skills/property-catalogue'/relative
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src/relative,dest)
(out/'AGENTS.md').write_text('# Independent discovery\n\n'+prompt+'\n')
files = sorted(p for p in out.rglob('*') if p.is_file())
manifest = ''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(out)}\n' for p in files)
(out/'SHA256SUMS').write_text(manifest)
print(f'Exported {len(files)} files. Supply the agreed scope and target snapshot separately.')
