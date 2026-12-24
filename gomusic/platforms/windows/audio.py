"""Windows Core Audio playback endpoints. Keep communications routing unchanged."""


def outputs(select=None):
    import comtypes
    from pycaw.constants import DEVICE_STATE, EDataFlow, ERole
    from pycaw.utils import AudioUtilities

    comtypes.CoInitialize()
    try:
        endpoints = AudioUtilities.GetAllDevices(
            data_flow=EDataFlow.eRender.value,
            device_state=DEVICE_STATE.ACTIVE.value | DEVICE_STATE.UNPLUGGED.value,
        )
        devices = [{"id": device.id, "name": device.FriendlyName or device.id,
                    "available": device.state.value == DEVICE_STATE.ACTIVE.value}
                   for device in endpoints]
        if select is not None:
            if not any(d["available"] and d["id"] == select for d in devices):
                raise ValueError("Output is no longer connected.")
            AudioUtilities.SetDefaultDevice(select, roles=[ERole.eConsole, ERole.eMultimedia])
        current = AudioUtilities.GetSpeakers().id if any(d["available"] for d in devices) else None
        return devices, current
    finally:
        comtypes.CoUninitialize()
