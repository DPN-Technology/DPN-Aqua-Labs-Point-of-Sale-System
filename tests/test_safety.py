import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.safety import classify,FacilityState
class X:
    online=True; leak=False; sensor_failed=False; flow=100; pump_failed=False
    temperature=78; ph=8.1; salinity=1.025; water_level=100
class TestSafety(unittest.TestCase):
    def test_nominal(self): self.assertEqual(classify(X()),FacilityState.NOMINAL)
    def test_heat(self): x=X();x.temperature=95;self.assertEqual(classify(x),FacilityState.CRITICAL)
    def test_leak(self): x=X();x.leak=True;self.assertEqual(classify(x),FacilityState.CRITICAL)
    def test_offline(self): x=X();x.online=False;self.assertEqual(classify(x),FacilityState.OFFLINE)
if __name__=="__main__":unittest.main()
