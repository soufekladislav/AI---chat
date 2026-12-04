"""Import the supplied official logo once; render deterministic local PWA icons.
No placeholder or avatar fallback: CI fails if the original logo cannot be obtained.
Subsequent builds use the versioned local source, not a network dependency.
"""
from pathlib import Path
import io,urllib.request
from PIL import Image,ImageOps,ImageDraw
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"static"/"brand"
SOURCE="https://www.freshcrackers.cz/wp-content/uploads/2023/10/Fresh-Crackers-Logo.png"
def main():
    OUT.mkdir(parents=True,exist_ok=True)
    path=OUT/"fresh-crackers-logo.png"
    if not path.exists():
        req=urllib.request.Request(SOURCE,headers={"User-Agent":"FreshChat-release-build/1.0"})
        with urllib.request.urlopen(req,timeout=25) as response:
            if not response.geturl().startswith("https://www.freshcrackers.cz/"):raise RuntimeError("Unexpected logo source")
            raw=response.read(5*1024*1024+1)
        if len(raw)>5*1024*1024:raise RuntimeError("Logo too large")
        with Image.open(io.BytesIO(raw)) as im:
            if im.format!="PNG" or im.width*im.height>16_000_000:raise RuntimeError("Invalid logo")
            im.verify()
        path.write_bytes(raw)
    with Image.open(path) as source:
        if source.format!="PNG":raise RuntimeError("Expected PNG source")
        logo=source.convert("RGBA")
    # Preserve the source. Circular white brand badge; opaque maskable background
    # and keep the full mark within the standard maskable safe zone.
    for size,filename,maskable in [(192,"icon-192.png",False),(512,"icon-512.png",False),(512,"icon-maskable-512.png",True)]:
        n=size*3
        canvas=Image.new("RGBA",(n,n),"#17251a" if maskable else (0,0,0,0))
        margin=round(n*(.13 if maskable else .035))
        draw=ImageDraw.Draw(canvas)
        draw.ellipse((margin,margin,n-margin-1,n-margin-1),fill="white",outline="#9EC415",width=max(2,round(n*.014)))
        ratio=.48 if maskable else .62
        fitted=ImageOps.contain(logo,(round(n*ratio),round(n*ratio)),Image.Resampling.LANCZOS)
        canvas.alpha_composite(fitted,((n-fitted.width)//2,(n-fitted.height)//2))
        image=canvas.resize((size,size),Image.Resampling.LANCZOS)
        (image.convert("RGB") if maskable else image).save(OUT/filename,optimize=True)
    print("Brand logo",logo.size,"and 192/512/maskable icons ready")
if __name__=="__main__":main()
