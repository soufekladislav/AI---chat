"""Import the supplied official logo once; render deterministic local PWA icons.
No placeholder or avatar fallback: CI fails if the original logo cannot be obtained.
Subsequent builds use the versioned local source, not a network dependency.
"""
from pathlib import Path
import io,urllib.request
from PIL import Image,ImageOps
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
    # Keep full logo and aspect ratio. Maskable icon has extra safe-zone padding.
    for size,filename,ratio in [(192,"icon-192.png",.86),(512,"icon-512.png",.86),(512,"icon-maskable-512.png",.55)]:
        canvas=Image.new("RGBA",(size,size),"white")
        fitted=ImageOps.contain(logo,(round(size*ratio),round(size*ratio)),Image.Resampling.LANCZOS)
        canvas.alpha_composite(fitted,((size-fitted.width)//2,(size-fitted.height)//2))
        canvas.convert("RGB").save(OUT/filename,optimize=True)
    print("Brand logo",logo.size,"and 192/512/maskable icons ready")
if __name__=="__main__":main()
