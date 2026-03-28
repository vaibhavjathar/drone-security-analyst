"""
I generated fake drone telemetry since we obviously don't have an actual drone 
to test with. Each frame gets a timestamp, location, description of what the 
camera supposedly sees, and GPS coordinates with an altitude reading. This 
lets me test the whole pipeline without needing real hardware or video feeds.
"""

from dataclasses import dataclass, asdict
from typing import List, Dict, Any


@dataclass
class DroneEvent:
    frame_id: int
    timestamp: str
    location: str
    description: str
    latitude: float
    longitude: float
    altitude: float

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class DroneSimulator:
    """Generates 20 frames of synthetic drone data for testing the security pipeline."""

    # base coords for the fake property
    BASE_LAT = 28.6139
    BASE_LON = 77.2090

    # where the cameras are positioned
    ZONES = {
        "main gate":      (28.6139, 77.2090),
        "garage":         (28.6142, 77.2093),
        "north perimeter":(28.6145, 77.2088),
        "side entrance":  (28.6137, 77.2096),
        "parking lot":    (28.6135, 77.2085),
        "back gate":      (28.6148, 77.2091),
    }

    def generate_session(self) -> List[Dict[str, Any]]:
        """Returns 20 frames of a full day — daytime stuff, then nighttime threats to test pattern detection."""
        raw_events = [
            # Morning through evening — normal stuff
            (1,  "06:00", "main gate",
             "Frame 1: Security guard performing morning perimeter check near main gate.",
             35.0),
            (2,  "07:30", "parking lot",
             "Frame 2: Two employees arriving in a silver sedan, entering parking lot.",
             30.0),
            (3,  "08:15", "main gate",
             "Frame 3: Delivery van (white, Amazon logo) stopped at main gate, driver scanning badge.",
             28.0),
            (4,  "09:00", "north perimeter",
             "Frame 4: Gardener mowing lawn near north perimeter fence. Normal activity.",
             32.0),
            (5,  "10:30", "garage",
             "Frame 5: Silver Honda Civic parked inside garage. No activity visible.",
             25.0),

            # ── KEY EVENT: Blue Ford F150 at garage (matches PDF sample output) ──
            (6,  "12:00", "garage",
             "Frame 6: Blue Ford F150 pickup truck entering garage through the main garage door. "
             "Driver not visible. Vehicle matches property owner's registered vehicle.",
             27.0),

            (7,  "12:45", "parking lot",
             "Frame 7: Two people eating lunch in parking lot near their cars. Normal activity.",
             30.0),
            (8,  "13:30", "main gate",
             "Frame 8: Courier on a motorcycle delivering a package at main gate. Guard present.",
             28.0),
            (9,  "14:00", "garage",
             "Frame 9: Blue Ford F150 exiting the garage. Driver waves at camera.",
             27.0),
            (10, "15:30", "side entrance",
             "Frame 10: Unidentified person tailgating an employee through side entrance without scanning badge. Could not see face clearly.",
             30.0),
            (11, "17:00", "main gate",
             "Frame 11: Multiple employees leaving through main gate. End of business hours.",
             28.0),
            (12, "18:30", "parking lot",
             "Frame 12: Parking lot mostly empty. One unfamiliar dark sedan parked in a corner spot with no employee sticker visible. Engine appears warm.",
             30.0),

            # Night starts — weird activity begins
            (13, "21:45", "back gate",
             "Frame 13: Unidentified person in dark clothing near back gate. Appears to be "
             "examining the lock. No vehicle visible.",
             28.0),

            # ── KEY EVENT: Person loitering at midnight (matches PDF sample output) ──
            (14, "00:01", "main gate",
             "Frame 14: Person in dark hoodie loitering near main gate. Has been standing "
             "in the same spot for several minutes. No badge or ID visible.",
             25.0),

            (15, "00:03", "side entrance",
             "Frame 15: Unknown dark-coloured vehicle parked without lights near side entrance. "
             "No driver or passengers visible. Engine appears off.",
             27.0),
            (16, "00:45", "north perimeter",
             "Frame 16: Shadow movement detected along north perimeter fence. Possible person "
             "attempting to climb or inspect the fence.",
             30.0),
            (17, "01:30", "main gate",
             "Frame 17: Same person from Frame 14 still loitering near main gate. Has moved "
             "slightly closer to the entrance.",
             25.0),
            (18, "02:00", "garage",
             "Frame 18: Motion detected near garage door. No person visible but door appears "
             "to have been tampered with. Lock may be compromised.",
             27.0),

            # Early morning — things quiet down
            (19, "04:30", "garage",
             "Frame 19: Blue Ford F150 parked outside garage at 04:30. Unusual time for this vehicle. No activity visible but vehicle was not here at 02:00.",
             28.0),
            (20, "06:00", "parking lot",
             "Frame 20: Morning shift security guard arriving. Performing perimeter walk. "
             "Property appears secure.",
             30.0),
        ]

        events = []
        for frame_id, ts, location, description, altitude in raw_events:
            lat, lon = self.ZONES.get(location, (self.BASE_LAT, self.BASE_LON))
            event = DroneEvent(
                frame_id=frame_id,
                timestamp=ts,
                location=location,
                description=description,
                latitude=lat + (frame_id * 0.00001),   # tiny drift per frame
                longitude=lon + (frame_id * 0.00001),
                altitude=altitude,
            )
            events.append(event.to_dict())

        return events
