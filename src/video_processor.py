"""
Extracts frames from a video file at a configurable interval and sends each
frame to Groq's Vision model for scene description. Packages the result in
the same dict format as DroneSimulator so the rest of the pipeline runs
unchanged.

Usage:
    python main.py --mode video --video footage.mp4 --interval 5 --location "main gate"
"""

import base64
import os
from datetime import datetime, timedelta
from typing import Dict, Any, Generator, List, Optional

import cv2
from groq import Groq


DEFAULT_INTERVAL_SEC = 5
DEFAULT_MODEL = os.getenv("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")

VISION_SYSTEM_PROMPT = """You are a security camera analyst monitoring an Indian property.
Describe this surveillance frame in 2-3 sentences. Focus specifically on:

PEOPLE: Count them. What are they wearing? Is anyone's face covered (hoodie, mask,
cloth)? Are they carrying bags, tools, or weapons? Are they NEAR the property
boundary (fence, wall, gate) or just passing on the road? Are they lingering/standing
still or walking past normally?

VEHICLES: Type, color, and any visible plates. Is the vehicle parked or moving? Are
lights on or off? Is it near the gate/entrance or just on the road?

BEHAVIOUR: Is anyone climbing, running, crouching, hiding, looking around nervously,
or trying to open something? Or is it completely normal routine activity?

IGNORE: Stray animals, weather conditions, and distant background objects that pose
no security relevance. Focus only on what matters for property security.

Be factual and specific. Describe behaviour, not just presence."""


class VideoProcessor:
    """Extract frames from video and describe them via Groq Vision API."""

    def __init__(
        self,
        video_path: str,
        interval_sec: float = DEFAULT_INTERVAL_SEC,
        location: str = "camera",
        start_time: Optional[str] = None,
        groq_client: Optional[Groq] = None,
    ):
        if not os.path.isfile(video_path):
            raise FileNotFoundError(f"Video file not found: {video_path}")

        if interval_sec <= 0:
            raise ValueError("Interval must be positive")
        self.video_path = video_path
        self.interval_sec = interval_sec
        self.location = location
        self.start_time = start_time or "00:00"
        self._client = groq_client or Groq()

        self._cap = cv2.VideoCapture(video_path)
        if not self._cap.isOpened():
            raise ValueError(f"Cannot open video file: {video_path}")

        self.fps = self._cap.get(cv2.CAP_PROP_FPS)
        if self.fps <= 0:
            self._cap.release()
            raise ValueError("Missing video frame rate")
        self.total_frames = int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.duration_sec = self.total_frames / self.fps if self.fps > 0 else 0

    def extract_frames(self) -> Generator[Dict[str, Any], None, None]:
        """
        Yield DroneEvent-compatible dicts, one per interval.
        Same shape as DroneSimulator output: frame_id, timestamp, location,
        description, latitude, longitude, altitude.
        Also saves each extracted frame as a JPEG thumbnail in data/frames/.
        """
        frame_interval = int(self.fps * self.interval_sec)
        if frame_interval < 1:
            frame_interval = 1

        # create thumbnails directory
        thumb_dir = os.path.join("data", "frames")
        os.makedirs(thumb_dir, exist_ok=True)

        base_time = datetime.strptime(self.start_time, "%H:%M")
        frame_id = 1
        current_frame_idx = 0

        while current_frame_idx < self.total_frames:
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, current_frame_idx)
            ret, frame = self._cap.read()
            if not ret:
                break

            elapsed = timedelta(seconds=(current_frame_idx / self.fps))
            ts = (base_time + elapsed).strftime("%H:%M:%S")

            # save thumbnail
            thumb_path = os.path.join(thumb_dir, f"frame_{frame_id:03d}.jpg")
            cv2.imwrite(thumb_path, frame, [cv2.IMWRITE_JPEG_QUALITY, 85])

            base64_image = self._encode_frame(frame)
            description = self._describe_frame(base64_image, frame_id)

            event = {
                "frame_id": frame_id,
                "timestamp": ts,
                "location": self.location,
                "description": description,
                "latitude": 0.0,
                "longitude": 0.0,
                "altitude": 0.0,
                "thumbnail": thumb_path,
            }
            yield event

            frame_id += 1
            current_frame_idx += frame_interval

        self._cap.release()

    def generate_session(self) -> List[Dict[str, Any]]:
        """Collect all frames into a list — same interface as DroneSimulator."""
        return list(self.extract_frames())

    def get_video_info(self) -> Dict[str, Any]:
        """Return metadata about the loaded video."""
        return {
            "path": self.video_path,
            "fps": round(self.fps, 2),
            "total_frames": self.total_frames,
            "duration_sec": round(self.duration_sec, 1),
            "interval_sec": self.interval_sec,
            "estimated_extractions": max(1, int(self.duration_sec / self.interval_sec)),
        }

    @staticmethod
    def _encode_frame(frame) -> str:
        """Convert an OpenCV BGR frame to a base64-encoded JPEG string."""
        _, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return base64.b64encode(buffer).decode("utf-8")

    def _describe_frame(self, base64_image: str, frame_id: int) -> str:
        """Send a base64 image to Groq Vision and return a text description."""
        try:
            response = self._client.chat.completions.create(
                model=DEFAULT_MODEL,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": VISION_SYSTEM_PROMPT},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{base64_image}",
                                },
                            },
                        ],
                    }
                ],
                temperature=0,
                max_tokens=300,
            )
            return f"Frame {frame_id}: {response.choices[0].message.content.strip()}"
        except Exception as e:
            print(f"  [Vision] Warning: API error on frame {frame_id} — {e}. Using fallback.")
            return self._fallback_description(frame_id)

    def _fallback_description(self, frame_id: int) -> str:
        """Generic description when Vision API fails."""
        return (
            f"Frame {frame_id}: Surveillance frame captured at {self.location}. "
            f"Visual analysis unavailable — scene contents could not be determined."
        )
