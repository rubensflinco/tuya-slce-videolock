"""Tests for optional secondary-camera access snapshots."""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from test_tuya_parsers import api  # noqa: E402


def _stub_homeassistant() -> None:
    """Provide only the Home Assistant APIs used by the modules under test."""
    for name in (
        "homeassistant",
        "homeassistant.components",
        "homeassistant.components.camera",
        "homeassistant.components.http",
        "homeassistant.core",
        "homeassistant.exceptions",
        "homeassistant.helpers",
        "homeassistant.helpers.event",
        "homeassistant.helpers.update_coordinator",
        "homeassistant.util",
        "homeassistant.util.dt",
    ):
        module = sys.modules.setdefault(name, types.ModuleType(name))
        if name in {
            "homeassistant",
            "homeassistant.components",
            "homeassistant.helpers",
            "homeassistant.util",
        }:
            module.__path__ = []

    camera = sys.modules["homeassistant.components.camera"]
    camera.async_get_image = AsyncMock()
    sys.modules["homeassistant.components.http"].HomeAssistantView = type(
        "HomeAssistantView", (), {}
    )
    core = sys.modules["homeassistant.core"]
    core.HomeAssistant = type("HomeAssistant", (), {})
    core.callback = lambda func: func
    sys.modules["homeassistant.exceptions"].HomeAssistantError = type(
        "HomeAssistantError", (Exception,), {}
    )

    class _Coordinator:
        @classmethod
        def __class_getitem__(cls, _item):
            return cls

        def __init__(self, *_args, **_kwargs):
            pass

    update_coordinator = sys.modules[
        "homeassistant.helpers.update_coordinator"
    ]
    update_coordinator.DataUpdateCoordinator = _Coordinator
    update_coordinator.UpdateFailed = type("UpdateFailed", (Exception,), {})
    sys.modules["homeassistant.helpers.event"].async_call_later = (
        lambda *_args, **_kwargs: None
    )

    dt = sys.modules["homeassistant.util.dt"]
    dt.utcnow = lambda: datetime.now(timezone.utc)
    dt.now = lambda: datetime.now().astimezone()


def _load_integration_module(name: str):
    root = Path(__file__).resolve().parents[1] / "custom_components" / "slce_videolock"
    spec = importlib.util.spec_from_file_location(
        f"custom_components.slce_videolock.{name}", root / f"{name}.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_stub_homeassistant()
snapshots = _load_integration_module("snapshots")
coordinator_module = _load_integration_module("coordinator")
const = sys.modules["custom_components.slce_videolock.const"]
DP_LOCK_MOTOR_STATE = const.DP_LOCK_MOTOR_STATE
DP_UNLOCK_FACE = const.DP_UNLOCK_FACE
DP_UNLOCK_PHONE_REMOTE = const.DP_UNLOCK_PHONE_REMOTE
DEFAULT_SECONDARY_CAMERA_DELAY_SECONDS = (
    const.DEFAULT_SECONDARY_CAMERA_DELAY_SECONDS
)
MAX_SECONDARY_CAMERA_DELAY_SECONDS = const.MAX_SECONDARY_CAMERA_DELAY_SECONDS
MIN_SECONDARY_CAMERA_DELAY_SECONDS = const.MIN_SECONDARY_CAMERA_DELAY_SECONDS
SNAPSHOT_KIND_SECONDARY_CAMERA = const.SNAPSHOT_KIND_SECONDARY_CAMERA
clamp_secondary_camera_delay_seconds = const.clamp_secondary_camera_delay_seconds
SnapshotGallery = snapshots.SnapshotGallery
SlceVideolockCoordinator = coordinator_module.SlceVideolockCoordinator


class _FakeHass:
    def __init__(self, config_dir: str) -> None:
        self.config = Mock()
        self.config.path = lambda *parts: str(Path(config_dir, *parts))
        self.services = Mock()
        self.services.async_call = AsyncMock()

    async def async_add_executor_job(self, func, *args):
        return func(*args)


def _gallery(config_dir: str) -> SnapshotGallery:
    gallery = SnapshotGallery(
        _FakeHass(config_dir),
        api=Mock(),
        device_id="test-lock",
        preferred_stream="rtsp",
        retention_days=1,
    )
    return gallery


class TestSecondaryCameraOptions(unittest.TestCase):
    def test_delay_defaults_and_is_clamped(self) -> None:
        self.assertEqual(
            clamp_secondary_camera_delay_seconds(None),
            DEFAULT_SECONDARY_CAMERA_DELAY_SECONDS,
        )
        self.assertEqual(
            clamp_secondary_camera_delay_seconds(-1),
            MIN_SECONDARY_CAMERA_DELAY_SECONDS,
        )
        self.assertEqual(
            clamp_secondary_camera_delay_seconds(999),
            MAX_SECONDARY_CAMERA_DELAY_SECONDS,
        )
        self.assertEqual(clamp_secondary_camera_delay_seconds("12"), 12)


class TestSecondaryCameraScheduling(unittest.TestCase):
    def _coordinator(self, camera_entity_id: str | None):
        coordinator = object.__new__(SlceVideolockCoordinator)
        coordinator.hass = Mock()
        coordinator.hass.async_create_task = Mock(
            side_effect=lambda coro: coro.close()
        )
        coordinator._snapshot_gallery = Mock()
        coordinator._snapshot_gallery.async_capture = AsyncMock()
        coordinator._snapshot_gallery.async_capture_secondary_camera = AsyncMock()
        coordinator.secondary_camera_entity_id = camera_entity_id
        coordinator.secondary_camera_delay_seconds = 8
        coordinator._update_interval_seconds = 60
        coordinator.device_id = "test-lock"
        coordinator.api = Mock()
        coordinator._event_entities = {}
        coordinator._last_event_timestamp_ms = 0
        coordinator._last_status_snapshot = {}
        coordinator._last_status_access_timestamp_ms = None
        coordinator._event_counts = {
            "doorbell": 0,
            "alarm": 0,
            "unlock": 0,
            "hijack": 0,
        }
        coordinator._last_doorbell_ts = 0
        coordinator._last_alarm_ts = 0
        coordinator._last_unlock_ts = 0
        coordinator._doorbell_armed = True
        coordinator._hijack_armed = True
        coordinator._pending_resets = {}
        return coordinator

    def test_unset_camera_keeps_secondary_capture_disabled(self) -> None:
        coordinator = self._coordinator(None)

        coordinator._schedule_snapshot("unlock", event_ts_ms=123)

        coordinator._snapshot_gallery.async_capture.assert_called_once()
        coordinator._snapshot_gallery.async_capture_secondary_camera.assert_not_called()
        self.assertEqual(coordinator.hass.async_create_task.call_count, 1)

    def test_selected_camera_and_delay_are_scheduled_after_unlock(self) -> None:
        coordinator = self._coordinator("camera.hallway")

        coordinator._schedule_snapshot("unlock", event_ts_ms=123)

        coordinator._snapshot_gallery.async_capture_secondary_camera.assert_called_once_with(
            "camera.hallway",
            delay_seconds=8,
            event_ts_ms=123,
        )
        self.assertEqual(coordinator.hass.async_create_task.call_count, 2)

    def test_requires_confirmed_unlock_event_timestamp(self) -> None:
        coordinator = self._coordinator("camera.hallway")

        coordinator._schedule_snapshot("unlock")

        coordinator._snapshot_gallery.async_capture_secondary_camera.assert_not_called()
        self.assertEqual(coordinator.hass.async_create_task.call_count, 1)

    def test_selected_camera_can_be_scheduled_from_observed_state(self) -> None:
        coordinator = self._coordinator("camera.hallway")

        coordinator._schedule_secondary_camera_capture(123)

        coordinator._snapshot_gallery.async_capture_secondary_camera.assert_called_once_with(
            "camera.hallway",
            delay_seconds=8,
            event_ts_ms=123,
        )


class TestSecondaryCameraCapture(unittest.IsolatedAsyncioTestCase):
    async def test_captures_selected_entity_after_delay_into_separate_folder(self) -> None:
        with tempfile.TemporaryDirectory() as config_dir:
            gallery = _gallery(config_dir)
            gallery._async_log_activity = AsyncMock()
            sleep = AsyncMock()
            with (
                patch(
                    "homeassistant.components.camera.async_get_image",
                    new=AsyncMock(
                        return_value=SimpleNamespace(content=b"jpeg bytes")
                    ),
                ) as get_image,
                patch(
                    "custom_components.slce_videolock.snapshots.asyncio.sleep",
                    new=sleep,
                ),
            ):
                path = await gallery.async_capture_secondary_camera(
                    "camera.hallway", delay_seconds=5, event_ts_ms=123
                )

            self.assertIsNotNone(path)
            assert path is not None
            self.assertEqual(
                path.parent,
                Path(config_dir)
                / const.SNAPSHOT_SUBDIR
                / "test-lock"
                / SNAPSHOT_KIND_SECONDARY_CAMERA,
            )
            self.assertEqual(path.read_bytes(), b"jpeg bytes")
            self.assertEqual(
                await gallery.async_list_snapshots(SNAPSHOT_KIND_SECONDARY_CAMERA),
                [path],
            )
            get_image.assert_awaited_once_with(gallery.hass, "camera.hallway")
            sleep.assert_awaited_once_with(5)

    async def test_facial_access_state_change_captures_once_across_polls(self) -> None:
        coordinator = TestSecondaryCameraScheduling()._coordinator(
            "camera.hallway"
        )
        coordinator._snapshot_gallery.async_capture = AsyncMock()
        coordinator._last_status_snapshot = {
            DP_UNLOCK_FACE: 0,
        }
        coordinator.hass.async_create_task = Mock(
            side_effect=lambda coro: coro.close()
        )
        coordinator.api.async_get_device = AsyncMock(
            return_value={"name": "Test lock", "online": True}
        )
        coordinator.api.async_get_status = AsyncMock(
            return_value={
                DP_UNLOCK_FACE: 1,
            }
        )

        await coordinator._async_update_data()
        await coordinator._async_update_data()

        coordinator._snapshot_gallery.async_capture_secondary_camera.assert_called_once()
        call = (
            coordinator._snapshot_gallery.async_capture_secondary_camera.call_args
        )
        self.assertEqual(call.args[0], "camera.hallway")
        self.assertEqual(call.kwargs["delay_seconds"], 8)
        self.assertIsInstance(call.kwargs["event_ts_ms"], int)
        self.assertGreater(call.kwargs["event_ts_ms"], 0)

    async def test_unlocked_state_transition_captures_without_method_dp(self) -> None:
        coordinator = TestSecondaryCameraScheduling()._coordinator(
            "camera.hallway"
        )
        coordinator._last_status_snapshot = {DP_LOCK_MOTOR_STATE: False}
        coordinator.api.async_get_device = AsyncMock(
            return_value={"name": "Test lock", "online": True}
        )
        coordinator.api.async_get_status = AsyncMock(
            return_value={DP_LOCK_MOTOR_STATE: True}
        )

        await coordinator._async_update_data()

        coordinator._snapshot_gallery.async_capture_secondary_camera.assert_called_once()

    async def test_remote_unlock_record_captures_without_local_unlock_service(self) -> None:
        coordinator = TestSecondaryCameraScheduling()._coordinator(
            "camera.hallway"
        )
        coordinator._last_event_timestamp_ms = 100
        coordinator._event_entities = {"unlock_event": Mock()}
        coordinator.api.async_get_device = AsyncMock(
            return_value={"name": "Test lock", "online": True}
        )
        coordinator.api.async_get_status = AsyncMock(
            return_value={DP_LOCK_MOTOR_STATE: False}
        )
        coordinator.api.async_get_latest_events = AsyncMock(
            side_effect=[
                (
                    [
                        {
                            "timestamp_ms": 200,
                            "record_id": "remote-1",
                            "dps": [{"unlock_phone_remote": 1}],
                        }
                    ],
                    [],
                    [],
                ),
                ([], [], []),
            ]
        )

        await coordinator._async_update_data()
        await coordinator._async_update_data()

        coordinator._snapshot_gallery.async_capture_secondary_camera.assert_called_once_with(
            "camera.hallway",
            delay_seconds=8,
            event_ts_ms=200,
        )

    async def test_state_and_unlock_record_for_same_poll_capture_once(self) -> None:
        coordinator = TestSecondaryCameraScheduling()._coordinator(
            "camera.hallway"
        )
        coordinator._last_event_timestamp_ms = 100
        coordinator._last_status_snapshot = {
            DP_LOCK_MOTOR_STATE: False,
            DP_UNLOCK_FACE: 0,
        }
        coordinator._event_entities = {"unlock_event": Mock()}
        coordinator.api.async_get_device = AsyncMock(
            return_value={"name": "Test lock", "online": True}
        )
        coordinator.api.async_get_status = AsyncMock(
            return_value={
                DP_LOCK_MOTOR_STATE: True,
                DP_UNLOCK_FACE: 1,
            }
        )
        coordinator.api.async_get_latest_events = AsyncMock(
            return_value=(
                [
                    {
                        "timestamp_ms": 200,
                        "record_id": "face-1",
                        "dps": [{"unlock_face": 1}],
                    }
                ],
                [],
                [],
            )
        )

        await coordinator._async_update_data()

        coordinator._snapshot_gallery.async_capture_secondary_camera.assert_called_once()

    async def test_late_unlock_record_does_not_repeat_state_edge_photo(self) -> None:
        coordinator = TestSecondaryCameraScheduling()._coordinator(
            "camera.hallway"
        )
        coordinator._last_event_timestamp_ms = 100
        coordinator._last_status_snapshot = {
            DP_LOCK_MOTOR_STATE: False,
            DP_UNLOCK_FACE: 0,
        }
        coordinator._event_entities = {"unlock_event": Mock()}
        coordinator.api.async_get_device = AsyncMock(
            return_value={"name": "Test lock", "online": True}
        )
        coordinator.api.async_get_status = AsyncMock(
            return_value={
                DP_LOCK_MOTOR_STATE: True,
                DP_UNLOCK_FACE: 1,
            }
        )
        event_ts = int(datetime.now(timezone.utc).timestamp() * 1000) - 1000
        coordinator.api.async_get_latest_events = AsyncMock(
            side_effect=[
                ([], [], []),
                (
                    [
                        {
                            "timestamp_ms": event_ts,
                            "record_id": "late-face-1",
                            "dps": [{"unlock_face": 1}],
                        }
                    ],
                    [],
                    [],
                ),
            ]
        )

        await coordinator._async_update_data()
        await coordinator._async_update_data()

        coordinator._snapshot_gallery.async_capture_secondary_camera.assert_called_once()

    async def test_retention_purges_old_secondary_camera_photos(self) -> None:
        with tempfile.TemporaryDirectory() as config_dir:
            gallery = _gallery(config_dir)
            await gallery.async_setup()
            folder = gallery.kind_dir(SNAPSHOT_KIND_SECONDARY_CAMERA)
            old_path = folder / "secondary_camera_20200101_010101.jpg"
            recent_path = folder / "secondary_camera_20260101_010101.jpg"
            old_path.write_bytes(b"old")
            recent_path.write_bytes(b"recent")
            os.utime(old_path, (0, 0))

            removed = await gallery.async_purge_expired()

            self.assertEqual(removed, 1)
            self.assertFalse(old_path.exists())
            self.assertTrue(recent_path.exists())


if __name__ == "__main__":
    unittest.main()
