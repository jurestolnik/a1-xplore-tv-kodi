"""A1 Xplore TV GO - Kodi addon for live TV channels."""

import sys
import os
import urllib.parse
from datetime import datetime, timezone

import xbmcgui
import xbmcplugin
import xbmcaddon

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "resources", "lib"))
from api import (
    ensure_session, graphql_query, get_setting, get_device_id,
    get_license_url, keep_alive, CHANNEL_LIST_ID
)

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1])
BASE_URL = sys.argv[0]

BANDWIDTH_MAP = {
    "0": 1000000,
    "1": 2000000,
    "2": 4000000,
    "3": 8000000,
    "4": 16000000,
    "5": 0,  # Max / unlimited
}


def build_url(action, **kwargs):
    params = {"action": action}
    params.update(kwargs)
    return "{}?{}".format(BASE_URL, urllib.parse.urlencode(params))


def now_utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def format_time(iso_str):
    """Format ISO datetime string to HH:MM in local timezone."""
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        local = dt.astimezone()
        return local.strftime("%H:%M")
    except Exception:
        return ""


def get_profile_id():
    """Fetch the user's profile ID via getSetupSteps."""
    data = graphql_query("getSetupSteps")
    return int(data["me"]["household"]["profiles"]["items"][0]["id"])


def list_channels():
    """List all live TV channels with current program info."""
    ensure_session()
    keep_alive()

    current_time = now_utc()
    all_channels = []
    cursor = None

    # Paginate through all channels
    while True:
        variables = {
            "firstChannels": 200,
            "channelListId": CHANNEL_LIST_ID,
            "currentTime": current_time,
            "logoWidth": 400,
            "logoHeight": 400,
        }
        if cursor:
            variables["channelAfterCursor"] = cursor

        data = graphql_query("liveTV", variables)
        channel_list = data.get("channelList", {})
        channels = channel_list.get("channels", {})
        edges = channels.get("edges", [])

        for edge in edges:
            node = edge.get("node", {})
            if node:
                all_channels.append(node)

        page_info = channels.get("pageInfo", {})
        if page_info.get("hasNextPage") and page_info.get("endCursor"):
            cursor = page_info["endCursor"]
        else:
            break

    xbmcplugin.setContent(HANDLE, "videos")

    for ch in all_channels:
        ch_id = ch.get("id", "")
        title = ch.get("title", "Unknown")
        # Check if channel is blocked or not subscribed
        personal = ch.get("personalInfo") or {}
        user_info = ch.get("userInfo") or {}
        blocked = personal.get("blocked", False)
        logo_url = ""
        if ch.get("logo") and ch["logo"].get("url"):
            logo_url = ch["logo"]["url"]

        # Current program info - currentEvent is aliased from eventsAt, returns items array
        current_event_data = ch.get("currentEvent") or {}
        items = current_event_data.get("items") or []
        event = items[0] if items else None
        label = title
        plot = ""
        thumb = logo_url

        if event:
            prog_title = event.get("title", "")
            start = format_time(event.get("start", ""))
            end = format_time(event.get("end", ""))
            if prog_title:
                label = "{} - {} {} - {}".format(title, start, end, prog_title)
            if start and end:
                plot = "{} - {} {}\n{}".format(title, start, end, prog_title)
            if event.get("thumbnail") and event["thumbnail"].get("url"):
                thumb = event["thumbnail"]["url"]

        li = xbmcgui.ListItem(label=label)
        li.setArt({"icon": logo_url, "thumb": thumb, "poster": logo_url, "fanart": thumb})
        li.setInfo("video", {"title": label, "plot": plot, "mediatype": "video"})
        li.setProperty("IsPlayable", "true")

        # Context menu for EPG
        ctx = [("Spored", "RunPlugin({})".format(
            build_url("epg", channel_id=ch_id, name=title)
        ))]
        li.addContextMenuItems(ctx)

        url = build_url("play", channel_id=ch_id)

        if blocked:
            li.setInfo("video", {"title": "[COLOR grey]{}[/COLOR]".format(label),
                                  "plot": "Kanal ni na voljo v vasem paketu."})
            li.setProperty("IsPlayable", "false")
            xbmcplugin.addDirectoryItem(HANDLE, "", li, False)
        else:
            xbmcplugin.addDirectoryItem(HANDLE, url, li, False)

    xbmcplugin.endOfDirectory(HANDLE)


def play_channel(channel_id):
    """Play a live TV channel with Widevine DRM."""
    ensure_session()

    # Stop any previous playback session
    prev_session = get_setting("playback_session_id") if hasattr(ADDON, "getSetting") else ""
    try:
        prev_session = ADDON.getSetting("playback_session_id")
    except Exception:
        prev_session = ""

    if prev_session:
        try:
            graphql_query("stopPlayback", {"input": {"sessionId": prev_session}})
        except Exception:
            pass

    # Request channel playback
    data = graphql_query("playChannel", {
        "input": {
            "channelId": channel_id,
            "replaceSessionId": None
        }
    })

    playback = data.get("playChannel", {}).get("playbackInfo", {})
    stream_url = playback.get("url", "")
    session_id = playback.get("sessionId", "")

    if not stream_url:
        xbmcgui.Dialog().notification("Xplore TV", "Stream ni na voljo", xbmcgui.NOTIFICATION_ERROR)
        return

    # Save playback session for cleanup
    ADDON.setSetting("playback_session_id", session_id or "")

    # Check for inputstream.adaptive / Widevine support
    try:
        import inputstreamhelper
        is_helper = inputstreamhelper.Helper("mpd", drm="com.widevine.alpha")
        if not is_helper.check_inputstream():
            xbmcgui.Dialog().notification("Xplore TV", "Widevine DRM ni na voljo", xbmcgui.NOTIFICATION_ERROR)
            return
    except ImportError:
        pass  # inputstreamhelper not available, try anyway

    li = xbmcgui.ListItem(path=stream_url)
    li.setMimeType("application/xml+dash")
    li.setContentLookup(False)

    li.setProperty("inputstream", "inputstream.adaptive")
    li.setProperty("inputstream.adaptive.manifest_type", "mpd")
    li.setProperty("inputstream.adaptive.license_type", "com.widevine.alpha")

    license_url = get_license_url()
    li.setProperty("inputstream.adaptive.license_key",
                    "{}||R{{SSM}}|".format(license_url))

    # Set bandwidth limit
    bw_setting = ADDON.getSetting("max_bandwidth") or "5"
    bw = BANDWIDTH_MAP.get(bw_setting, 0)
    if bw > 0:
        li.setProperty("inputstream.adaptive.max_bandwidth", str(bw))

    xbmcplugin.setResolvedUrl(HANDLE, True, li)


def show_epg(channel_id, name):
    """Show today's EPG for a channel in a modal dialog."""
    ensure_session()

    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%dT00:00:00.000Z")

    try:
        data = graphql_query("channelGuide", {
            "channelId": channel_id,
            "start": today,
            "duration": 86400
        })
    except Exception as e:
        xbmcgui.Dialog().notification("Xplore TV", "Napaka pri nalaganju sporeda", xbmcgui.NOTIFICATION_ERROR)
        return

    channel = data.get("channel", {})
    events_data = channel.get("events", {})
    events = events_data.get("items", [])

    lines = []
    now_marker_added = False
    for event in events:
        start = format_time(event.get("start", ""))
        end = format_time(event.get("end", ""))
        prog_title = event.get("title", "")

        try:
            event_end = datetime.fromisoformat(event["end"].replace("Z", "+00:00"))
            event_start = datetime.fromisoformat(event["start"].replace("Z", "+00:00"))
            is_current = event_start <= now < event_end
            is_past = event_end <= now
        except Exception:
            is_current = False
            is_past = False

        if is_current:
            lines.append("[COLOR yellow]> {} - {}  {}[/COLOR]".format(start, end, prog_title))
            now_marker_added = True
        elif is_past:
            lines.append("[COLOR grey]{} - {}  {}[/COLOR]".format(start, end, prog_title))
        else:
            lines.append("{} - {}  {}".format(start, end, prog_title))

    if lines:
        text = "\n".join(lines)
    else:
        text = "Spored ni na voljo."

    xbmcgui.Dialog().textviewer("Spored: {}".format(name), text)


def play_catchup(event_id):
    """Play a catch-up event."""
    ensure_session()

    # Stop previous playback
    try:
        prev_session = ADDON.getSetting("playback_session_id")
        if prev_session:
            graphql_query("stopPlayback", {"input": {"sessionId": prev_session}})
    except Exception:
        pass

    data = graphql_query("catchupEvent", {
        "input": {
            "eventId": event_id,
            "replaceSessionId": None
        }
    })

    playback = data.get("catchupEvent", {}).get("playbackInfo", {})
    stream_url = playback.get("url", "")
    session_id = playback.get("sessionId", "")

    if not stream_url:
        xbmcgui.Dialog().notification("Xplore TV", "Predvajanje ni na voljo", xbmcgui.NOTIFICATION_ERROR)
        return

    ADDON.setSetting("playback_session_id", session_id or "")

    try:
        import inputstreamhelper
        is_helper = inputstreamhelper.Helper("mpd", drm="com.widevine.alpha")
        if not is_helper.check_inputstream():
            return
    except ImportError:
        pass

    li = xbmcgui.ListItem(path=stream_url)
    li.setMimeType("application/xml+dash")
    li.setContentLookup(False)
    li.setProperty("inputstream", "inputstream.adaptive")
    li.setProperty("inputstream.adaptive.manifest_type", "mpd")
    li.setProperty("inputstream.adaptive.license_type", "com.widevine.alpha")
    li.setProperty("inputstream.adaptive.license_key",
                    "{}||R{{SSM}}|".format(get_license_url()))

    xbmcplugin.setResolvedUrl(HANDLE, True, li)


def router():
    """Route plugin calls to the correct function."""
    params = dict(urllib.parse.parse_qsl(sys.argv[2].lstrip("?")))
    action = params.get("action")

    if action is None:
        list_channels()
    elif action == "play":
        play_channel(params["channel_id"])
    elif action == "epg":
        show_epg(params["channel_id"], params.get("name", ""))
    elif action == "catchup":
        play_catchup(params["event_id"])
    else:
        list_channels()


if __name__ == "__main__":
    try:
        router()
    except Exception as e:
        xbmcgui.Dialog().notification("Xplore TV", str(e), xbmcgui.NOTIFICATION_ERROR, 5000)
        import traceback
        import xbmc
        xbmc.log("plugin.video.xploretv: " + traceback.format_exc(), xbmc.LOGERROR)
