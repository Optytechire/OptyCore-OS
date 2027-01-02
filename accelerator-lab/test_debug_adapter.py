import unittest
from hardware.generate_debug_adapter import schematic,pcb,NETS,ROOT

class DebugAdapterTests(unittest.TestCase):
    def test_generated_files(self):
        self.assertEqual((ROOT/"debug_adapter.kicad_sch").read_text(),schematic())
        self.assertEqual((ROOT/"debug_adapter.kicad_pcb").read_text(),pcb())
    def test_two_pads_and_trace_per_net(self):
        text=pcb()
        for i,net in enumerate(NETS,1):
            self.assertEqual(text.count(f'(net {i} "{net}")'),3)
            self.assertEqual(text.count(f'(net {i})'),1)
            self.assertEqual(schematic().count(f'(label "{net}"'),2)
