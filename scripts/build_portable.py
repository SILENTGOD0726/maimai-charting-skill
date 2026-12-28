"""Build the single-file offline browser edition from pinned upstream archives."""
import base64
import hashlib
import html
import io
import json
from pathlib import Path
import sys
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
URL = "https://registry.npmjs.org/pyodide/-/pyodide-0.27.7.tgz"
INTEGRITY = "RUSVJlhQdfWfgO9hVHCiXoG+nVZQRS5D9FzgpLJ/VcgGBLSAKoPL8kTiOikxbHQm1kRISeWUBdulEgO26qpSRA=="
NOTICES = {
    "pyodide": ("pyodide/pyodide/0.27.7","1f256ecad192880510e84ad60474eab7589218784b9a50bc7ceee34c2b91f1d5"),
    "python": ("python/cpython/v3.12.7","3b2f81fe21d181c499c59a256c8e1968455d6689d269aa85373bfb6af41da3bf"),
    "emscripten": ("emscripten-core/emscripten/3.1.58","620a78084fc7ca97c0b5dea9abf891f3ffcadfdbf305276f099c9c4e12fc1d86"),
}


def get(path,url):
    return path.read_bytes() if path.exists() else urllib.request.urlopen(url,timeout=90).read()


def encode(data):
    return base64.b64encode(data).decode("ascii")


def build(output,cache):
    archive = get(cache/URL.split("/")[-1],URL)
    if encode(hashlib.sha512(archive).digest()) != INTEGRITY:
        raise ValueError("Unexpected Pyodide archive")
    notices = [(ROOT/"LICENSE").read_text("utf8")]
    for name,(src,digest) in NOTICES.items():
        data = get(cache/(name+".license"),"https://raw.githubusercontent.com/"+src+"/LICENSE")
        if hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError("Unexpected notice: "+name)
        repo,tag = src.rsplit("/",1)
        notices.append(name+" · https://github.com/"+repo+"/tree/"+tag+"\n"+data.decode())
    def read(name):
        return (ROOT/name).read_text("utf8")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        def file(name):
            return tar.extractfile("package/"+name).read()
        runtime = file("pyodide.js").decode()+"\n"+file("pyodide.asm.js").decode()+"\n"
        bundle = {n:encode(file(n)) for n in ["python_stdlib.zip","pyodide.asm.wasm","pyodide-lock.json"]}
    for stem in ("quick_lint","chart_review","music_review","project_lessons","studio_core","local_chart","phrasing","phrase_review"):
        bundle[stem+".py"]=encode((ROOT/"scripts"/(stem+".py")).read_bytes())
    worker = runtime+"const bundle="+json.dumps(bundle)+";\nconst example="+json.dumps(
        read("assets/gesture-ab.draft.txt"))+";\nconst lessons="+read("assets/lessons.example.json")+";\n"+read("studio/worker.js")
    page = read("studio/index.html").replace('href="/bear.svg"', 'href="data:image/svg+xml;base64,'+encode((ROOT/"studio/bear.svg").read_bytes())+'"')
    page = page.replace('src="/bear.svg"', 'src="data:image/svg+xml;base64,'+encode((ROOT/"studio/bear.svg").read_bytes())+'"')
    page = page.replace('<link rel="stylesheet" href="/ui.css">','<style>'+read("studio/ui.css")+'</style>')
    page = page.replace('<meta charset="utf-8">','''<meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' blob:; worker-src blob:; style-src 'unsafe-inline'; media-src blob:; img-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'">''')
    page = page.replace('<script src="/signal.js"></script><script src="/audition.js"></script><script src="/app.js"></script>',
        '<details><summary>开源软件许可与源码地址</summary><pre style="white-space:pre-wrap">'+html.escape("\n\n".join(notices))+
        '</pre></details><script type="text/plain" id="worker-code">'+worker.replace("</script","<\\/script")+
        '</script><script>'+read("studio/portable.js")+"\n"+read("studio/signal.js")+"\n"+read("studio/audition.js")+"\n"+read("studio/app.js")+'</script>')
    if 'id="worker-code"' not in page:
        raise ValueError("Missing offline worker")
    output.write_bytes(page.encode("utf8"))


if __name__=="__main__":
    build(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else Path.cwd())
