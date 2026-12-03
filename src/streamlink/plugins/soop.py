"""
$description TV and live video game broadcasts, artist performances and personal daily-life video blogs & shows.
$url play.sooplive.com
$url play.sooplive.co.kr
$url play.afreecatv.com
$type live
$metadata id
$metadata author
$metadata title
"""

from __future__ import annotations

import argparse
import re
from requests import Response   ### custom ###
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from streamlink.session import Streamlink

from streamlink.exceptions import NoStreamsError
from streamlink.logger import getLogger
from streamlink.plugin import Plugin, pluginargument, pluginmatcher
from streamlink.utils.args import num   ### custom ###
from streamlink.plugin.api import validate
from streamlink.stream.hls import HLSStream, HLSStreamReader, HLSStreamWriter, HLSSegment ### custom ### 


log = getLogger(__name__)


class SoopHLSStreamWriter(HLSStreamWriter):
    def should_filter_segment(self, segment):
        return "preloading" in segment.uri or super().should_filter_segment(segment)
    ### custom ###
    def write(self, segment: HLSSegment, result: Response, *data):
        if segment.num % 100 == 0 and self.stream.vodInfo is not None:
            self.stream.vodInfo.get_vod_auth(self.session)
        super().write(segment, result, *data)
    ### /custom ###


class SoopHLSStreamReader(HLSStreamReader):
    __writer__ = SoopHLSStreamWriter


class SoopHLSStream(HLSStream):
    __reader__ = SoopHLSStreamReader
    ### custom ###
    def __init__(self, session: Streamlink, url: str, isVod: bool = False, vodInfo: SoopVodInfo = None,  **kwargs):
        self.isVod = isVod
        self.vodInfo = vodInfo
        super().__init__(session, url, **kwargs)


class SoopVodInfo():
    url: str
    strm_id: str
    bno: int
    sub_upload_type: str
    def __init__(self, url: str, strm_id: str, bno: int, sub_upload_type: str = ""):
        self.url = url
        self.strm_id = strm_id
        self.bno = bno
        self.sub_upload_type = sub_upload_type
    
    def get_vod_auth(self, session: Streamlink):
        if self.sub_upload_type:
            signed_cookies = self._get_vod_auth(session)
            if signed_cookies:
                for c in signed_cookies.split(";"):
                    if not c:
                        continue
                    c = c.strip().split("=")
                    session.http.cookies.set(c[0], c[1])

    def _get_vod_auth(self, session: Streamlink):
        return session.http.post(
            "https://live.sooplive.com/api/private_auth.php",
            data={
                "type": "vod",
                "strm_id": self.strm_id,
                "title_no": self.bno,
                "url": self.url,
            },
            schema=validate.Schema(
                validate.parse_json(),
                {
                    "result": validate.transform(int),
                    "data": validate.all(
                        {
                            "signed_cookie" : str,
                        },
                        validate.get("signed_cookie")
                    )
                },
                validate.get("data")
            )
        )
    ### /custom ###


@pluginmatcher(
    re.compile(r"https?://play\.(sooplive\.com|sooplive\.co\.kr|afreecatv\.com)/(?P<channel>\w+)(?:/(?P<bno>\d+))?"),
)
@pluginargument(
    "username",
    sensitive=True,
    requires=["password"],
    metavar="USERNAME",
    help="The username used to register with sooplive.com.",
)
@pluginargument(
    "password",
    sensitive=True,
    metavar="PASSWORD",
    help="A sooplive.com account password to use with --soop-username.",
)
@pluginargument(        ### custom ###
    "second-password",
    sensitive=True,
    metavar="SECOND_PASSWORD",
    help="A sooplive.com account password.",
)   ### /custom
@pluginargument(
    "purge-credentials",
    action="store_true",
    help="Purge cached Soop credentials to initiate a new session and reauthenticate.",
)
@pluginargument(
    "stream-password",
    metavar="STREAM_PASSWORD",
    help="The password for the stream.",
)
@pluginargument(    ### custom ###
    "video-sequence",
    type=num(int, ge=1),
    metavar="VIDEO_SEQUENCE",
    default=1,
    help="vod.sooplive.com video sequence to get. default is 1."
)       ### /custom ###
@pluginargument(
    "afreeca-username",
    argument_name="afreeca-username",
    sensitive=True,
    help=argparse.SUPPRESS,
)
@pluginargument(
    "afreeca-password",
    argument_name="afreeca-password",
    sensitive=True,
    help=argparse.SUPPRESS,
)
@pluginargument(
    "afreeca-purge-credentials",
    argument_name="afreeca-purge-credentials",
    action="store_true",
    help=argparse.SUPPRESS,
)
@pluginargument(
    "afreeca-stream-password",
    argument_name="afreeca-stream-password",
    help=argparse.SUPPRESS,
)
class Soop(Plugin):
    _OPTIONS_DEPRECATED = {
        "afreeca-username": "username",
        "afreeca-password": "password",
        "afreeca-purge-credentials": "purge-credentials",
        "afreeca-stream-password": "stream-password",
    }

    CDN_TYPE_MAPPING = {
        "gs_cdn": "gs_cdn_pc_web",
        "lg_cdn": "lg_cdn_pc_web",
    }

    CHANNEL_RESULT_OK = 1
    CHANNEL_LOGIN_REQUIRED = -6

    CHANNEL_API_URL = "https://live.sooplive.com/afreeca/player_live_api.php"
    CHANNEL_API_DATA_COMMON = {
        "from_api": "0",
        "mode": "landing",
        "player_type": "html5",
        "stream_type": "common",
    }

    VIDEOS_VIEW_URL = "https://api.m.sooplive.com/station/video/a/view" ### custom ###

    STREAM_PASSWORD_PROTECTED = "Y"

    AUTH_CHECK_URL = "https://afevent2.sooplive.com/api/get_private_info.php"

    LOGIN_URL = "https://login.sooplive.com/app/LoginAction.php"
    LOGIN_RESULT_OK = 1
    CHANNEL_SECOND_LOGIN_REQUIRED = -11 ### custom ###

    _schema_channel = validate.Schema(
        validate.parse_json(),
        {
            "CHANNEL": {
                "RESULT": validate.transform(int),
                validate.optional("BPWD"): validate.any(str, None),
                validate.optional("BNO"): validate.any(str, None),
                validate.optional("RMD"): validate.any(str, None),
                validate.optional("AID"): validate.any(str, None),
                validate.optional("CDN"): validate.any(str, None),
                validate.optional("BJNICK"): validate.any(str, None),
                validate.optional("TITLE"): validate.any(str, None),
                validate.optional("VIEWPRESET"): [
                    {
                        "label": str,
                        "name": str,
                    },
                ],
            },
        },
        validate.get("CHANNEL"),
    )

    ### custom ###
    _schema_videos_view = validate.Schema(
        validate.parse_json(),
        {
            "result": validate.transform(int),
            "data": validate.all(
                {
                    "files": [
                        validate.all(
                            {
                                "file_order": validate.transform(int),
                                "file": validate.url(),
                                "quality": [ str ],
                                "quality_info": [
                                    validate.all(
                                        {
                                            "label": str,
                                            "file": validate.url(),
                                        },
                                        validate.union_get("label", "file")
                                    )
                                ]
                            },
                            validate.union_get(
                                "file_order", 
                                "file"
                            )
                        )
                    ],
                    "bj_id": str,
                    "adult_status": str,
                    "grade": int,           # age-grade (0 or 19)
                    "subscribed_view": int, # VIDEO_SUBSCRIPTION_REQUIRED(-6303) or 1
                    "sub_upload_type": str, # subscription upload type ("all_board" or "")
                },
                validate.union_get("bj_id", "adult_status", "subscribed_view", "sub_upload_type", "files")
            )
        },
        validate.get("data"),
    )

    ### /custom ###

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for opt_deprecated, opt_name in self._OPTIONS_DEPRECATED.items():
            if (opt_value := self.options.get(opt_deprecated)) and not self.options.get(opt_name):
                self.options.set(opt_name, opt_value)

        if self.options.get("purge_credentials"):
            self.clear_cookies()
            log.info("All credentials were successfully removed")

    def _get_channel_info(self, channel, broadcast) -> tuple[int, str, str, str, str, str, str, list[dict[str, str]]]:
        return self.session.http.post(
            self.CHANNEL_API_URL,
            data={
                **self.CHANNEL_API_DATA_COMMON,
                "type": "live",
                "bid": channel,
                "bno": broadcast,
                "pwd": "",
            },
            schema=validate.Schema(
                self._schema_channel,
                validate.union_get(
                    "RESULT",
                    "BNO",
                    "BJNICK",
                    "TITLE",
                    "RMD",
                    "CDN",
                    "BPWD",
                    "VIEWPRESET",
                ),
            ),
        )

    def _get_hls_key(self, channel, broadcast, quality, pwd) -> tuple[int, str]:
        return self.session.http.post(
            self.CHANNEL_API_URL,
            data={
                **self.CHANNEL_API_DATA_COMMON,
                "type": "aid",
                "bid": channel,
                "bno": broadcast,
                "pwd": pwd or "",
                "quality": quality,
            },
            schema=validate.Schema(
                self._schema_channel,
                validate.union_get("RESULT", "AID"),
            ),
        )

    def _get_stream_info(self, rmd, cdn, broadcast, quality) -> str | None:
        return self.session.http.get(
            f"{rmd}/broad_stream_assign.html",
            params={
                "return_type": next((v for k, v in self.CDN_TYPE_MAPPING.items() if k in cdn), cdn),
                "broad_key": f"{broadcast}-common-{quality}-hls",
            },
            schema=validate.Schema(
                validate.parse_json(),
                {
                    validate.optional("view_url"): validate.url(),
                    "stream_status": str,
                },
                validate.get("view_url"),
            ),
        )

    def _get_hls_stream(self, rmd, cdn, channel, broadcast, quality, pwd):
        result, aid = self._get_hls_key(channel, broadcast, quality, pwd)
        if result != self.CHANNEL_RESULT_OK:
            return

        view_url = self._get_stream_info(rmd, cdn, broadcast, quality)
        if not view_url:
            return

        return SoopHLSStream(self.session, view_url, params={"aid": aid})

    def _get_bno(self):
        bno = self.session.http.get(
            self.url,
            schema=validate.Schema(
                re.compile(r"window\.nBroadNo\s*=\s*(?P<bno>\d+);"),
                validate.none_or_all(validate.get("bno")),
            ),
        )
        if not bno:
            raise NoStreamsError("Could not find broadcast number")

        return bno

    def _check_auth(self):
        return self.session.http.get(
            self.AUTH_CHECK_URL,
            schema=validate.Schema(
                validate.parse_json(),
                {"CHANNEL": {"LOGIN_ID": str}},
                validate.get(("CHANNEL", "LOGIN_ID")),
                validate.transform(lambda login_id: len(login_id) > 0),
            ),
        )

    def _login(self, username, password):
        result = self.session.http.post(
            self.LOGIN_URL,
            data={
                "szWork": "login",
                "szType": "json",
                "szUid": username,
                "szPassword": password,
                "isSaveId": "true",
                "isSavePw": "false",
                "isSaveJoin": "false",
                "isLoginRetain": "Y",
            },
            schema=validate.Schema(
                validate.parse_json(),
                {
                    "RESULT": validate.transform(int),
                },
                validate.get("RESULT"),
            ),
        )

        if result == self.CHANNEL_SECOND_LOGIN_REQUIRED:  ### custom ###
            log.debug("Required second login. Attempting to second login")  ### custom ###
            return self._second_login(username)     ### custom ###

        if result != self.LOGIN_RESULT_OK:
            return False

        self.save_cookies()
        return True

### custom ###
    def _second_login(self, username):
        second_password = self.get_option("second-password")
        if not second_password:
            log.error("Second password is not provided. Please provide a second password using --soop-second-password.")
            return False

        result = self.session.http.post(
            self.LOGIN_URL,
            data={
                "szWork": "second_login",
                "szType": "json",
                "szUid": username,
                "szPassword": second_password,
                "isSaveId": "true",
                "isSavePw": "false",
                "isSaveJoin": "false",
                "isLoginRetain": "Y",
            },
            schema=validate.Schema(
                validate.parse_json(),
                {
                    "RESULT": validate.transform(int),
                },
                validate.get("RESULT"),
            ),
        )

        if result != self.LOGIN_RESULT_OK:
            return False

        self.save_cookies()
        return True
    

    def _get_auth(self):
        login_username = self.get_option("username")
        login_password = self.get_option("password")
        authed = False
        if self.session.http.cookies.get_dict(domain=".sooplive.com"):
            if authed := self._check_auth():
                log.debug("Authentication using stored credentials was successful")
            else:
                log.error("Authentication using stored credentials has failed. Please re-authenticate or purge credentials.")

        if not authed and login_username and login_password:
            log.debug("Attempting to login using username and password")
            if self._login(login_username, login_password):
                log.info("Login was successful")
            else:
                log.error("Login has failed")
        
    
    def _get_vod_auth(self, url, strm_id, bno):
        return self.session.http.post(
            self.PRIVATE_API_URL,
            data={
                "type": "vod",
                "strm_id": strm_id,
                "title_no": bno,
                "url": url,
            },
            schema=validate.Schema(
                validate.parse_json(),
                {
                    "result": validate.transform(int),
                    "data": validate.all(
                        {
                            "signed_cookie" : str,
                        },
                        validate.get("signed_cookie")
                    )
                },
                validate.get("data")
            )
        )

    def _get_video_info(self, bno):
        return self.session.http.post(
            self.VIDEOS_VIEW_URL,
            data={
                "nTitleNo": bno,
                "nApiLevel": 11,
                "nPlaylistIdx": 0,
            },
            schema=validate.Schema(
                self._schema_videos_view
            ),
        )
        

    def _get_videos(self):
        video_sequence = self.get_option("video_sequence")


        self.session.http.headers.update({
            "Referer": self.url,
            "Origin": "https://vod.sooplive.com",
        })

        self._get_auth()

        bno = self.match["bno"]

        strm_id, adult_status, subscribed_view, sub_upload_type, files = self._get_video_info(bno)

        if not files:
            message = "This stream is "
            if adult_status != "pass":
                message += "for adults only,"
            if subscribed_view < 0:
                message += "for subscribers only,"
            if adult_status == "pass" and subscribed_view >= 0:
                message += "unavailable."
            log.error(message)
            return

        for file_order, file in files:
            if file_order == video_sequence:
                if sub_upload_type:
                    signed_cookies = self._get_vod_auth(file, strm_id, bno)
                    if signed_cookies:
                        for c in signed_cookies.split(";"):
                            if not c:
                                continue
                            c = c.strip().split("=")
                            self.session.http.cookies.set(c[0], c[1])
                yield from SoopHLSStream.parse_variant_playlist(
                    self.session,
                    file,
                    isVod=True,
                    vodInfo=SoopVodInfo(file, strm_id, bno, sub_upload_type)
                ).items()
                return

    def _get_live(self):
        stream_password = self.get_option("stream-password")
        self._get_auth()

        channel = self.match["channel"]
        bno = self.match["bno"] or self._get_bno()

        result, self.id, self.author, self.title, rmd, cdn, bpwd, viewpreset = self._get_channel_info(channel, bno)
        if result == self.CHANNEL_LOGIN_REQUIRED:
            log.error("Login required")
            return
        if result != self.CHANNEL_RESULT_OK:
            return

        if not self.id or not rmd:
            return

        streams = {}
        for item in viewpreset:
            if item["name"] == "auto":
                continue
            if hls_stream := self._get_hls_stream(
                rmd=rmd,
                cdn=cdn,
                channel=channel,
                broadcast=self.id,
                quality=item["name"],
                pwd=stream_password,
            ):
                streams[item["label"]] = hls_stream

        if not streams and bpwd == self.STREAM_PASSWORD_PROTECTED:
            log.error("Stream is password protected")
            return

        return streams

    def _get_streams(self):
        self.session.http.headers.update({
            "Referer": self.url,
            "Origin": "https://play.sooplive.com",
        })

        if self.matches["live"]:
            return self._get_live()
        elif self.matches["video"]:
            return self._get_videos()
        
    ### /custom ###

__plugin__ = Soop
