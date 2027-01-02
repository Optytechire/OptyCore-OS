"""Audit the vendor XC7A200T FBG676 CSV before generating a full symbol candidate."""
import argparse
import csv
import io
import json
import re
import zipfile
from pathlib import Path
from .main_pcie import LANES
from .main_package import package_files

def parse_csv(raw):
    rows=list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    for i,row in enumerate(rows):
        names=[s.strip().lower() for s in row]
        if "pin" in names and "pin name" in names:
            cols={k:names.index(k) for k in ("pin","pin name")}
            if "bank" in names: cols["bank"]=names.index("bank")
            break
    else: raise ValueError("vendor CSV header not found")
    pins={}
    for row in rows[i+1:]:
        if len(row)<=max(cols.values()): continue
        ball=row[cols["pin"]].strip().upper()
        if not re.fullmatch(r"[A-Z]{1,2}[1-9][0-9]?",ball): continue
        if ball in pins: raise ValueError(f"duplicate ball {ball}")
        name=row[cols["pin name"]].strip()
        if not name: raise ValueError(f"blank pin name {ball}")
        pins[ball]={"name":name,"bank":row[cols["bank"]].strip() if "bank" in cols else ""}
    return pins

def expected_name(row):
    lane,polarity,_,_=row
    if lane=="REFCLK": return f"MGTREFCLK0{polarity}_216"
    return f"MGTP{lane[:2]}{polarity}{3-int(lane[2:])}_216"

def audit(pins):
    if len(pins)!=676: raise ValueError(f"expected exactly 676 package balls, found {len(pins)}")
    for row in LANES:
        ball=row[2]
        if pins.get(ball,{}).get("name","").upper()!=expected_name(row):
            raise ValueError(f"vendor pin mismatch: {ball} expected {expected_name(row)}, got {pins.get(ball)}")
    return {"package":"XC7A200T-FBG676","balls":len(pins),"verified_pcie_signal_balls":len(LANES),
            "electrical_review_complete":False}

def quote(s): return json.dumps(s,ensure_ascii=True)
def symbol(pins):
    """Generate an intentionally passive, non-qualified multipart symbol.
    All pin identities are preserved; bank power and pin electrical types
    require manual review before attaching any net or footprint.
    """
    name="XC7A200T_FBG676_REVIEW"
    lines=['(kicad_symbol_lib (version 20231120) (generator "kicad_symbol_editor")',
           f'(symbol "{name}" (pin_names (offset 0.508)) (in_bom yes) (on_board yes)',
           '(property "Reference" "U" (at 0 2.54 0) (effects (font (size 1.27 1.27))))',
           f'(property "Value" "{name}" (at 0 -2.54 0) (effects (font (size 1.27 1.27))))']
    ordered=sorted(pins.items(),key=lambda x:(x[1]["bank"],x[0]))
    for unit,start in enumerate(range(0,len(ordered),28),1):
        chunk=ordered[start:start+28]
        lines.append(f'(symbol "{name}_{unit}_1" (rectangle (start -2.54 1.27) (end 45.72 {-2.54*(len(chunk)-1)-1.27:.2f}) (stroke (width 0.254) (type default)) (fill (type background)))')
        for i,(ball,p) in enumerate(chunk):
            lines.append(f'(pin passive line (at -5.08 {-2.54*i:.2f} 0) (length 2.54) (name {quote(p["name"])} (effects (font (size 1.27 1.27)))) (number "{ball}" (effects (font (size 1.27 1.27)))))')
        lines.append(')')
    return "\n".join(lines+['))',''])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path);p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    with zipfile.ZipFile(args.archive) as z:
        candidates=[x for x in z.namelist() if x.lower().endswith(".csv") and "xc7a200t" in x.lower() and "fbg676" in x.lower()]
        if len(candidates)!=1: raise ValueError(f"expected one vendor package CSV; found {candidates}")
        if z.getinfo(candidates[0]).file_size>2_000_000: raise ValueError("unexpected CSV size")
        pins=parse_csv(z.read(candidates[0]))
    report=audit(pins)
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/"pin_audit.json").write_text(json.dumps(report,indent=2)+"\n")
    (args.out/"XC7A200T_FBG676_REVIEW.kicad_sym").write_text(symbol(pins))
    print(json.dumps(report))
    print(json.dumps(package_files(pins,args.out)))

if __name__=="__main__": main()

