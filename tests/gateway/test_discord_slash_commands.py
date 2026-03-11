"""Tests for native Discord slash command fast-paths."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
import sys

import pytest

from gateway.config import PlatformConfig


def _ensure_discord_mock():
    if "discord" in sys.modules and hasattr(sys.modules["discord"], "__file__"):
        return

    discord_mod = MagicMock()
    discord_mod.Intents.default.return_value = MagicMock()
    discord_mod.DMChannel = type("DMChannel", (), {})
    discord_mod.Thread = type("Thread", (), {})
    discord_mod.Interaction = object
    discord_mod.app_commands = SimpleNamespace(
        describe=lambda **kwargs: (lambda fn: fn),
    )

    ext_mod = MagicMock()
    commands_mod = MagicMock()
    commands_mod.Bot = MagicMock
    ext_mod.commands = commands_mod

    sys.modules.setdefault("discord", discord_mod)
    sys.modules.setdefault("discord.ext", ext_mod)
    sys.modules.setdefault("discord.ext.commands", commands_mod)


_ensure_discord_mock()

import gateway.platforms.discord as discord_platform  # noqa: E402
from gateway.platforms.discord import DiscordAdapter  # noqa: E402


class FakeTree:
    def __init__(self):
        self.commands = {}

    def command(self, *, name, description):
        def decorator(fn):
            self.commands[name] = fn
            return fn

        return decorator


@pytest.fixture
def adapter():
    config = PlatformConfig(enabled=True, token="fake-token")
    adapter = DiscordAdapter(config)
    adapter._client = SimpleNamespace(tree=FakeTree())
    return adapter


@pytest.mark.asyncio
async def test_registers_native_thread_slash_command(adapter):
    adapter._handle_thread_create_slash = AsyncMock()
    adapter._register_slash_commands()

    command = adapter._client.tree.commands["thread"]
    interaction = SimpleNamespace(
        response=SimpleNamespace(defer=AsyncMock()),
    )

    await command(interaction, name="Planning", message="", auto_archive_duration=1440)

    interaction.response.defer.assert_awaited_once_with(ephemeral=True)
    adapter._handle_thread_create_slash.assert_awaited_once_with(interaction, "Planning", "", 1440)


@pytest.mark.asyncio
async def test_registers_native_channel_slash_command(adapter):
    adapter._handle_channel_create_slash = AsyncMock()
    adapter._register_slash_commands()

    command = adapter._client.tree.commands["channel"]
    interaction = SimpleNamespace(
        response=SimpleNamespace(defer=AsyncMock()),
    )

    await command(interaction, name="planning-room", topic="Roadmap", nsfw=True)

    interaction.response.defer.assert_awaited_once_with(ephemeral=True)
    adapter._handle_channel_create_slash.assert_awaited_once_with(interaction, "planning-room", "Roadmap", True)


@pytest.mark.asyncio
async def test_handle_thread_create_slash_reports_success(adapter, monkeypatch):
    monkeypatch.setattr(
        "tools.discord_tool._create_thread",
        AsyncMock(return_value={"success": True, "thread_id": "555", "thread_name": "Planning"}),
    )
    interaction = SimpleNamespace(
        channel_id=123,
        user=SimpleNamespace(display_name="Jezza"),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    await adapter._handle_thread_create_slash(interaction, "Planning", "Kickoff", 1440)

    interaction.followup.send.assert_awaited_once()
    args, kwargs = interaction.followup.send.await_args
    assert "<#555>" in args[0]
    assert kwargs["ephemeral"] is True


@pytest.mark.asyncio
async def test_handle_thread_create_slash_reports_failure(adapter, monkeypatch):
    monkeypatch.setattr(
        "tools.discord_tool._create_thread",
        AsyncMock(return_value={"error": "nope"}),
    )
    interaction = SimpleNamespace(
        channel_id=123,
        user=SimpleNamespace(display_name="Jezza"),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    await adapter._handle_thread_create_slash(interaction, "Planning", "", 1440)

    interaction.followup.send.assert_awaited_once_with("Failed to create thread: nope", ephemeral=True)


@pytest.mark.asyncio
async def test_handle_channel_create_slash_reports_success(adapter, monkeypatch):
    monkeypatch.setattr(
        "tools.discord_tool._create_channel",
        AsyncMock(return_value={"success": True, "channel_id": "777", "channel_name": "planning-room"}),
    )
    interaction = SimpleNamespace(
        channel_id=123,
        user=SimpleNamespace(display_name="Jezza"),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    await adapter._handle_channel_create_slash(interaction, "planning-room", "Roadmap", False)

    interaction.followup.send.assert_awaited_once()
    args, kwargs = interaction.followup.send.await_args
    assert "<#777>" in args[0]
    assert kwargs["ephemeral"] is True


@pytest.mark.asyncio
async def test_handle_channel_create_slash_reports_failure(adapter, monkeypatch):
    monkeypatch.setattr(
        "tools.discord_tool._create_channel",
        AsyncMock(return_value={"error": "nope"}),
    )
    interaction = SimpleNamespace(
        channel_id=123,
        user=SimpleNamespace(display_name="Jezza"),
        followup=SimpleNamespace(send=AsyncMock()),
    )

    await adapter._handle_channel_create_slash(interaction, "planning-room", "", False)

    interaction.followup.send.assert_awaited_once_with("Failed to create channel: nope", ephemeral=True)
