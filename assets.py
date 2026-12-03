"""Load decoded runtime data. No original archives or CPU ROMs are read."""
from pathlib import Path
import json
from PIL import Image
from dataclasses import dataclass
ROOT=Path(__file__).resolve().parent
@dataclass
class Assets:
    terrain: bytes
    palette: dict
    bg: list
    fg: list
    sprites: list
    tables: dict
    areas: list

def load_assets(path=None):
    root=Path(path) if path is not None else ROOT/'assets'
    def sheet(name,count,w,h):
        with Image.open(root/name) as im:
            if im.mode!='L' or im.size!=(16*w,((count+15)//16)*h): raise ValueError(f'Invalid index sheet: {name}')
            return [im.crop((i%16*w,i//16*h,(i%16+1)*w,(i//16+1)*h)).tobytes() for i in range(count)]
    def read(name): return json.loads((root/name).read_text())
    terrain=(root/'terrain_tiles.bin').read_bytes()
    if len(terrain)!=65536: raise ValueError('Invalid terrain tile grid')
    palette=read('palette.json'); tables=read('tables.json'); areas=read('areas.json')
    if len(areas)!=16 or len(palette['rgb'])!=128: raise ValueError('Invalid asset data')
    return Assets(terrain,palette,sheet('background.png',512,8,8),sheet('characters.png',512,8,8),sheet('sprites.png',320,16,16),tables,areas)
