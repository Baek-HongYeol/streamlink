"""
$description South Korean live-streaming platform for Virtual entertainment, Gaming and other creative content.
$url ci.me
$type live, vods
$metadata id
$metadata author
$metadata category
$metadata title
"""

import logging
import re
from urllib.parse import parse_qsl, urlparse

from streamlink.plugin import Plugin, pluginmatcher
from streamlink.plugin.api import validate
from streamlink.stream.hls import HLSStream
from time import strptime, mktime ### custom ###
import calendar ### custom ###


log = logging.getLogger(__name__)

class CimeAPI:
    _CHANNELS_LIVE_DETAIL_URL = "https://ci.me/api/app/channels/{channel_slug}/live"
    _VIDEOS_URL = "https://ci.me/api/app/videos/{video_id}"
    #_CHANNELS_LIVE_PLAYBACK_URL = "https://api.chzzk.naver.com/service/v1/channels/{channel_id}/live-playback-json"
    #_CLIP_URL = "https://api.chzzk.naver.com/service/v1/play-info/clip/{clip_id}"

    def __init__(self, session):
        self._session = session

    def _query_api(self, url, *schemas):
        return self._session.http.get(
            url,
            acceptable_status=(200, 400, 404),
            schema=validate.Schema(
                validate.parse_json(),
                validate.any(
                    validate.all(
                        {
                            "statusCode": int,
                            "message": str,
                        },
                        validate.transform(lambda data: ("error", data["message"])),
                    ),
                    validate.all(
                        {
                            "code": 200,
                            "data": None,
                        },
                        validate.transform(lambda _: ("success", None)),
                    ),
                    validate.all(
                        {
                            "code": 200,
                            "data": dict,
                        },
                        validate.get("data"),
                        *schemas,
                        validate.transform(lambda data: ("success", data)),
                    ),
                ),
            ),
        )

    def get_live_detail(self, slug):
        return self._query_api(
            self._CHANNELS_LIVE_DETAIL_URL.format(channel_slug=slug),
            {
                "id": str,
                "state": str,
                "title": validate.any(str, None),
                "openedAt": validate.any(str, None),
                "playback": validate.all(
                    {
                        "url": validate.url(),
                        "urlUhd": validate.any(
                            validate.url(),
                            None,
                        ),
                        "canWatchUhd": bool,
                        "isMultitrack": bool,
                    },
                    validate.union_get(
                        "url",
                        "urlUhd",
                        "canWatchUhd",
                    ),
                ),
                "isAdult": bool,
                "channel": validate.all(
                    {
                        "name": str,
                    },
                    validate.get("name"),
                ),
            },
            validate.union_get(
                "playback",
                "state",
                "id",
                "channel",
                "title",
                "isAdult",
                "openedAt",
            ),
        )

    def get_video_detail(self, video_id):
        return self._query_api(
            self._VIDEOS_URL.format(video_id=video_id),
            {
                "id": str,
                "title": str,
                "isAdult": bool,
                "state": str,
                "openedAt": str,
                "playbackUrl": validate.url(),
            },
            validate.union_get("playbackUrl", "state", "openedAt", "isAdult")
        )

@pluginmatcher(
    name="live",
    pattern=re.compile(
        r"https?://ci\.me/@(?P<channel_slug>[^/?]+)/live",
    ),
)
@pluginmatcher(
    name="vods",
    pattern=re.compile(
        r"https?://ci\.me/@(?P<channel_slug>[^/?]+)/vods/(?P<video_id>[^/?]+)",
    ),
)
class Cime(Plugin):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._api = CimeAPI(self.session)
    
    def _get_live(self, channel_slug):
        datatype, data = self._api.get_live_detail(channel_slug)
        if datatype == "error":
            log.error(data)
            return
        if data is None:
            return
        playback, status, self.id, self.author, self.title, isAdult, openedAt = data
        if status != "ACTIVE":
            log.error("The stream is unavailable")
            return
        if playback is None:
            log.error(f"This stream is {'for adults only' if isAdult else 'unavailable'}")
            return

        ## opendAt to timestamp : 
        startTimestamp = calendar.timegm(strptime(openedAt, '%Y-%m-%dT%H:%M:%S.%fZ'))        
        url, urlUhd, canWatchUhd = playback
        if canWatchUhd:
            url = urlUhd
        yield from HLSStream.parse_variant_playlist(
            self.session,
            url,
            ffmpeg_options={"copyts": True},
        ).items()
        return


    def _get_vod(self, video_id):
        datatype, data = self._api.get_video_detail(video_id)
        if datatype == "error":
            log.error(data)
            return
        if data is None:
            return
        playbackUrl, status, openedAt, isAdult = data
        if status != "ACTIVE":
            log.error("The stream is unavailable")
            return
        if playbackUrl is None:
            log.error(f"This stream is {'for adults only' if isAdult else 'unavailable'}")
            return
        
        yield from HLSStream.parse_variant_playlist(
            self.session,
            playbackUrl,
            ffmpeg_options={"copyts": True},
        ).items()
        return

    def _get_streams(self):
        if self.matches["live"]:
            return self._get_live(self.match["channel_slug"])
        elif self.matches["vods"]:
            return self._get_vod(self.match["video_id"])

__plugin__ = Cime