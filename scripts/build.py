"""Publish only approved frontend assets to Vercel CDN."""
from shutil import copyfile, copytree
import subprocess
import os
from backend.paths import ROOT, PUBLIC, FRONTEND, STATIC

def main():
    subprocess.run(["npm.cmd" if os.name == "nt" else "npm", "run", "build"], cwd=ROOT, check=True)
    copytree(ROOT / FRONTEND / "hero" / "images", ROOT / FRONTEND / STATIC / "hero" / "images", dirs_exist_ok=True)
    target = ROOT / PUBLIC / STATIC
    target.mkdir(parents=True, exist_ok=True)
    for name in ("style.css", "admin.css", "layout.css", "layout.js", "app.js", "loading.js", "customer-gallery.js", "admin-icon.svg", "logo-barbershop.png"):
        copyfile(ROOT / FRONTEND / STATIC / name, target / name)
    copytree(ROOT / FRONTEND / STATIC / "hero", target / "hero", dirs_exist_ok=True)
    copytree(ROOT / FRONTEND / STATIC / "hairstyles", target / "hairstyles", dirs_exist_ok=True)
    print("Prepared public frontend assets.")

if __name__ == "__main__":
    main()
