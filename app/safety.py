from enum import Enum
class FacilityState(str,Enum):
    NOMINAL="NOMINAL"; WARNING="WARNING"; CRITICAL="CRITICAL"; OFFLINE="OFFLINE"

def classify(t):
    if not getattr(t,"online",True): return FacilityState.OFFLINE
    if getattr(t,"leak",False): return FacilityState.CRITICAL
    if getattr(t,"sensor_failed",False): return FacilityState.CRITICAL
    if getattr(t,"flow",100)>0 and getattr(t,"pump_failed",False): return FacilityState.CRITICAL
    if getattr(t,"temperature",78)>=90: return FacilityState.CRITICAL
    if getattr(t,"ph",8.1)<7.0 or getattr(t,"ph",8.1)>9.0: return FacilityState.CRITICAL
    if getattr(t,"salinity",1.025)<1.015 or getattr(t,"salinity",1.025)>1.035: return FacilityState.CRITICAL
    if getattr(t,"water_level",100)>115 or getattr(t,"water_level",100)<80: return FacilityState.CRITICAL
    return FacilityState.NOMINAL
