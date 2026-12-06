"""Refine the local level's vegetation and place the start in the left lane."""
import argparse
from pathlib import Path,PurePosixPath
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile,ZIP_DEFLATED
from build import LEVEL

def refine(source,dest):
    if dest.exists():raise ValueError("Choose an unused destination")
    with TemporaryDirectory(dir=dest.parent) as t, ZipFile(source) as z:
        root=Path(t);base=root/"input";patch=root/"patch"
        required={"art/terrains/terrain.ter","mapng_source/export_report.json","main/MissionGroup/PlayerDropPoints/items.level.json"}
        for k in z.namelist():
            if not k.startswith(LEVEL) or k.endswith("/"):continue
            rel=k[len(LEVEL):]
            if rel not in required and not rel.startswith(("forest/","main/MissionGroup/Decal_Roads/")):continue
            if ".." in PurePosixPath(rel).parts or "\\" in rel or ":" in rel:raise ValueError(rel)
            file=base/rel;file.parent.mkdir(parents=True,exist_ok=True);file.write_bytes(z.read(k))
        command=["node",str(Path(__file__).with_name("vegetation.cjs")),str(base),str(patch)]
        habitats=Path(__file__).with_name("sources")/"natural-england-habitats.geojson"
        if habitats.is_file():command.append(str(habitats))
        subprocess.run(command,check=True)
        packed=root/"refined.zip"
        with ZipFile(packed,"w",ZIP_DEFLATED,compresslevel=2) as out:
            for member in z.infolist():
                path=member.filename
                replacement=patch/path[len(LEVEL):] if path.startswith(LEVEL) and ".." not in PurePosixPath(path).parts else None
                data=replacement.read_bytes() if replacement and replacement.is_file() else z.read(member)
                out.writestr(member,data)
        packed.rename(dest)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);p.add_argument("destination",type=Path)
    a=p.parse_args();refine(a.source,a.destination)
