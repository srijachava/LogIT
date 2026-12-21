"""Export public workspaces without local data or credentials."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import tarfile
import os
from dotenv import dotenv_values

os.umask(0o077)
root=Path(__file__).resolve().parents[1]
os.chdir(root)
src=root/"frontend"
with tempfile.TemporaryDirectory(dir=root/".local") as temporary:
    work=Path(temporary)
    shutil.copytree(src/"app",work/"app",ignore=shutil.ignore_patterns(".env*","*.key","*.pem"))
    for f in ("tsconfig.json","package.json","package-lock.json"):
        shutil.copyfile(src/f,work/f)
    (work/"node_modules").symlink_to(src/"node_modules",target_is_directory=True)
    (work/"next.config.mjs").write_text('export default {output:"export",trailingSlash:true,devIndicators:false}')
    p=work/"app/status/page.tsx"
    p.write_text(p.read_text().replace("No services are published yet.","LogIT status API and PostgreSQL responded successfully.").replace("Sign in to LogIT","Back to LogIT"))
    subprocess.run(["node_modules/.bin/next","build","--webpack"],cwd=work,check=True,env={"PATH":os.environ["PATH"],"HOME":str(work),"NEXT_TELEMETRY_DISABLED":"1","NEXT_PUBLIC_WORKSPACES":"true"})
    values=[v.encode() for k,v in dotenv_values('.env').items() if v and any(x in k for x in ('KEY','SECRET','TOKEN','PASSWORD','DATABASE_URL','EMAIL'))]
    values.extend(p.read_bytes().strip() for p in Path('.local').glob('*.key'))
    with tarfile.open('.local/public-site.tgz','w:gz') as out:
        for file in (work/"out").rglob('*'):
            if not file.is_file():continue
            body=file.read_bytes()
            if file.is_symlink() or file.suffix not in ('.txt','.html','.js','.css','.woff2') or any(v and v in body for v in values+[b'PRIVATE KEY-----',b'/Users/',b'@gmail.com']):
                raise ValueError("Unsafe or unexpected export")
            out.add(file,arcname=str(file.relative_to(work/"out")))

    with tarfile.open('.local/cloud-update.tgz','w:gz') as out:
        for folder, prefix, patterns in [('backend','api/',('app/*.py','app/schema.sql','requirements.lock','Dockerfile','.dockerignore')),('deploy/oracle','',('compose.yaml','Caddyfile'))]:
            for pattern in patterns:
                for file in Path(folder).glob(pattern):
                    body=file.read_bytes()
                    if file.is_symlink() or any(v and v in body for v in values+[b'PRIVATE KEY-----',b'/Users/',b'@gmail.com']):
                        raise ValueError("Unsafe export: "+file.name)
                    out.add(file,arcname=prefix+str(file.relative_to(folder)))
