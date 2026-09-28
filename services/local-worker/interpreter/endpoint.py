"""Which kind of thing is the sound coming out of?

The product has to work on speakers and on headphones with no settings at all -
a demo on a big screen with speakers must work, and so must a headset. That
means asking Windows rather than asking the user.

Core Audio tags every render endpoint with a form factor, which is exactly the
question we need answered: Headphones and Headset mean the sound is on someone's
head and the microphone cannot hear it; Speakers, LineLevel, SPDIF and HDMI mean
it is in the room and the microphone can.

Unknown maps to SPEAKERS deliberately. Guessing "headphones" would disable the
last-resort echo guard on a machine we know nothing about, and the cost of being
wrong in that direction is the far end hearing our own translation come back.

Changes are noticed by polling, not by Core Audio's notification callback.
IMMNotificationClient means implementing a COM interface and being called on a
thread that is not ours; a 2-second poll of one property is a few microseconds
of work, cannot deadlock the audio path, and catches a swapped headset inside
one caption. The cost is up to 2 seconds of staleness, which is smaller than the
gate tail it controls.
"""

from __future__ import annotations

import threading
import time

# PKEY_AudioEndpoint_FormFactor and PKEY_Device_EnumeratorName, spelled the way
# pycaw hands them back: "{GUID} pid".
PK_FORM_FACTOR = "{1DA5D803-D492-4EDD-8C23-E0C0FFEE7F0E} 0"
PK_ENUMERATOR = "{A45C254E-DF1C-4EFD-8020-67D146A850E0} 24"

# mmdeviceapi.h, EndpointFormFactor.
FORM_FACTORS = {
    0: "RemoteNetworkDevice", 1: "Speakers", 2: "LineLevel", 3: "Headphones",
    4: "Microphone", 5: "Headset", 6: "Handset", 7: "UnknownDigitalPassthrough",
    8: "SPDIF", 9: "HDMI", 10: "UnknownFormFactor",
}
ON_YOUR_HEAD = {3, 5}                          # Headphones, Headset
# Everything else, including unknown, and including 4 (Microphone) - which
# cannot occur on a render endpoint, but is listed so that no code Windows can
# return falls through without an answer.
IN_THE_ROOM = {0, 1, 2, 4, 6, 7, 8, 9, 10}


class Endpoint:
    """The current default render endpoint, and whether it is in the room."""

    def __init__(self, name: str = "unknown", form_factor: int | None = None,
                 enumerator: str = "", error: str | None = None):
        self.name = name
        self.form_factor = form_factor
        self.enumerator = enumerator
        self.error = error

    @property
    def headphones(self) -> bool:
        return self.form_factor in ON_YOUR_HEAD

    @property
    def bluetooth(self) -> bool:
        return self.enumerator.upper().startswith("BTH")

    @property
    def kind(self) -> str:
        """The word shown in the overlay strip. Informational, not a control."""
        return "headphones" if self.headphones else "speakers"

    @property
    def form_factor_name(self) -> str:
        return FORM_FACTORS.get(self.form_factor, f"code {self.form_factor}")

    def as_event(self) -> dict:
        return {"type": "endpoint", "kind": self.kind, "device": self.name,
                "form_factor": self.form_factor_name, "bluetooth": self.bluetooth,
                **({"error": self.error} if self.error else {})}

    def __eq__(self, other) -> bool:
        return (isinstance(other, Endpoint) and other.name == self.name
                and other.form_factor == self.form_factor)


def read() -> Endpoint:
    """Ask Core Audio. Never raises: a failure here must not stop a call."""
    try:
        from pycaw.pycaw import AudioUtilities
        dev = AudioUtilities.GetSpeakers()
        props = dev.properties or {}
        ff = props.get(PK_FORM_FACTOR)
        return Endpoint(name=str(dev.FriendlyName),
                        form_factor=int(ff) if isinstance(ff, int) else None,
                        enumerator=str(props.get(PK_ENUMERATOR) or ""))
    except Exception as e:
        # Unknown means "assume the sound is in the room", which is the safe half.
        return Endpoint(error=f"{type(e).__name__}: {e}")


class Watcher:
    """Polls the default endpoint and calls back when it changes."""

    def __init__(self, on_change, interval: float = 2.0):
        self.on_change = on_change
        self.interval = interval
        self.current = read()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval):
            try:
                now = read()
            except Exception:
                continue                       # never let this thread die
            if now != self.current:
                self.current = now
                try:
                    self.on_change(now)
                except Exception:
                    pass

    def stop(self) -> None:
        self._stop.set()


if __name__ == "__main__":
    e = read()
    print(f"{e.kind:11} {e.form_factor_name:12} bluetooth={e.bluetooth}  {e.name}")
    if e.error:
        print("  error:", e.error)
