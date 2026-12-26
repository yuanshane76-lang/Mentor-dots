# -*- mode: python ; coding: utf-8 -*-


from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files
import pypdfium2_raw

a = Analysis(
    ['desktop.py'],
    pathex=[],
    binaries=[(str(Path(pypdfium2_raw.__file__).parent/'pdfium.dll'),'pypdfium2_raw')],
    datas=collect_data_files('pptx')+collect_data_files('pypdfium2_raw')+collect_data_files('pypdfium2')+[('library.html','.'),('icons.json', '.'), ('index.html', '.'), ('Lucide-LICENSE', '.'), ('MentorSkill-LICENSE', '.')],
    hiddenimports=['webview.platforms.edgechromium','win32timezone','winrt.windows.foundation','winrt.windows.foundation.collections','winrt.windows.graphics'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
for f in Path('.venv/Lib/site-packages/winrt').rglob('*.pywinrt'):
    a.datas.append((str(f.relative_to('.venv/Lib/site-packages')),str(f),'DATA'))
a.datas += [('learning.js','learning.js','DATA'),('campus.html','campus.html','DATA'),('Mentor-dots.ico','Mentor-dots.ico','DATA')]
a.datas += [(name, name, 'DATA') for name in ('maus_runtime_guard.mjs', 'maus_mcp_relay.mjs')]
a.datas.append(('openmausbot-revision.txt', '../scripts/openmausbot-revision.txt', 'DATA'))
for asset in ("lesson_view.js","reading.js","reading.css","quick_import.css","preparation.css","preparation.js","builder.css","builder.js","workspace.css","workspace.js","syllabus.js","syllabus.css","pedagogy.css","return.js","return.css","identity.js","identity.css","campus.js","campus.css","dialogs.js","Mentor-dots.svg"):
    a.datas.append((asset,asset,"DATA"))
for skill in ('course-ppt-tutor','student-memory','concept-check','deep-inquiry','conversation-reflection',
              'learning-guardian','learning-goal-manager','multi-domain-dashboard','progress-tracker','search'):
    a.datas.append((f'mentor-skills/{skill}/SKILL.md',f'../skills/{skill}/SKILL.md','DATA'))
a.datas.append(('mentor-skills/search/LICENSE','../skills/search/LICENSE','DATA'))
for agent_file in ('office_worker.mjs','office.mjs'):
    path=f'tutor-agent/{agent_file}'
    a.datas.append((path,path,'DATA'))
# A packaged build can include the Office tools and KaTeX after npm ci.
if Path('tutor-agent/node_modules').is_dir():
    a.datas.extend((str(f),str(f),'DATA') for f in Path('tutor-agent/node_modules').rglob('*') if f.is_file())
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Mentor-dots',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['Mentor-dots.ico'],
)
