"""AC701-derived regulator candidates and DDR3 VTT review circuit."""
import json
from pathlib import Path
from .main_pcie import uid,block_symbol,instance,wire_label,effect

# Reference regulator MAX ratings from UG952 Tables 1-31 and 1-32,
# not the measured or calculated load of the OptyCore card.
RAILS=[
 ("VCCINT",1.0,"LMZ31710",10),("VCCAUX",1.8,"LMZ31506",6),
 ("VCCBRAM",1.0,"LMZ31503",3),("FPGA_1V5",1.5,"LMZ31506",6),
 ("VCCO_VADJ",2.5,"LMZ31506",6),("FPGA_1V8",1.8,"LMZ31503",3),
 ("FPGA_3V3",3.3,"LMZ31506",6),("MGTAVCC",1.0,"LMZ31503",3),
 ("MGTAVTT",1.2,"LMZ31503",3)]
BANKS={"0":"FPGA_3V3","12":"VCCO_VADJ","13":"FPGA_1V8","14":"FPGA_3V3","15":"VCCO_VADJ","16":"VCCO_VADJ","33":"FPGA_1V5","34":"FPGA_1V5","35":"FPGA_1V5"}
# TI TPS51200 Figure 7-6 based circuit; external enable/sequence explicitly unresolved.
VTT_PINS=[("1","REFIN","DDR_REFIN"),("2","VLDOIN","FPGA_1V5"),("3","VO","DDR_VTT"),
 ("4","PGND","GND"),("5","VOSNS","DDR_VTT"),("6","VTTREF","DDR_VREF"),
 ("7","EN","DDR_VTT_EN"),("8","GND","GND"),("9","PGOOD","DDR_VTT_PGOOD"),
 ("10","VIN","VCCO_VADJ"),("EP","THERMAL_PAD","GND")]
PASSIVES=[
 ("R1","10k","FPGA_1V5","DDR_REFIN"),("R2","10k","DDR_REFIN","GND"),
 ("R3","100k","VCCO_VADJ","DDR_VTT_PGOOD"),
 ("C1","10uF","DDR_VTT","GND"),("C2","10uF","DDR_VTT","GND"),("C3","10uF","DDR_VTT","GND"),
 ("C4","1000pF","DDR_REFIN","GND"),("C5","0.1uF","DDR_VREF","GND"),("C6","1uF","VCCO_VADJ","GND"),
 ("C7","10uF","FPGA_1V5","GND"),("C8","10uF","FPGA_1V5","GND")]

def generate(out):
    out=Path(out)
    report={"source":"AMD UG952 Tables 1-3, 1-31, 1-32; TI TPS51200 Figure 7-6",
            "input_nominal_v":12,"bank_reference_rails":BANKS,
            "rails":[{"net":n,"volts":v,"candidate":p,"reference_rating_a":a,"required_current_a":None} for n,v,p,a in RAILS],
            "ddr_termination":{"part":"TPS51200","nominal_v":0.75,"pins":VTT_PINS,"passives":PASSIVES},
            "sequencer_candidate":"UCD90120A","actual_load_budget_complete":False,"fabrication_ready":False}
    (out/"main_power_candidates.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    sheet=uid("vtt-sheet")
    lines=[f'(kicad_sch (version 20231120) (generator "eeschema") (uuid "{sheet}") (paper "A3") (lib_symbols']
    lines+=block_symbol("TPS51200_REVIEW","U",[(p,n) for p,n,_ in VTT_PINS])
    lines+=block_symbol("PASSIVE_REVIEW","C",[("1","A"),("2","B")])
    lines.append(")")
    lines+=instance("TPS51200_REVIEW","U301",85,38.1,[(p,n) for p,n,_ in VTT_PINS])
    for i,(_,_,net) in enumerate(VTT_PINS):lines+=wire_label("U301",i,85,38.1+2.54*i,net)
    for i,(ref,value,a,b) in enumerate(PASSIVES):
        x=185+(i%2)*100;y=35+(i//2)*32
        lines+=instance("PASSIVE_REVIEW",ref,x,y,[("1","A"),("2","B")])
        lines+=wire_label(ref,0,x,y,a)+wire_label(ref,1,x,y+2.54,b)
        lines.append(f'(text "{value}" (at {x+12.7} {y+10.16} 0) {effect()} (uuid "{uid("vtt-value-"+ref)}"))')
    lines.append(f'(text "DDR VTT REVIEW - sequence, load, footprints and PCB unqualified. EP is logical exposed pad." (at 20 15 0) {effect()} (uuid "{uid("vtt-warning")}"))')
    lines.append(")")
    data="\n".join(lines).replace(uid("sheet"),sheet).replace('(project "main_pcie_slice"','(project "main_ddr_vtt_review"')+"\n"
    (out/"main_ddr_vtt_review.kicad_sch").write_text(data,encoding="utf-8")
    return report
