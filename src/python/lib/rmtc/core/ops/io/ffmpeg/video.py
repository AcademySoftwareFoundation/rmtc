# SPDX-License-Identifier: Apache-2.0
# Copyright Contributors to the RMTC Project

import subprocess
import json
from pathlib import Path

import numpy as np

from rmtc.ops.io import IO
from rmtc.system import RMTCException
from rmtc.ops.assets import Video


class H264(IO):
    """
    Reader/writer for H264 videos using FFMPEG command line
    """

    def __init__(
        self,
        name=None,
    ):
        super(H264, self).__init__(name=name)

    def create_name(self, artifact):
        return str(Path(artifact.name + ".mp4"))

    def get_scheme(self):
        return "file"

    def get_artifact_types(self):
        return (Video,)

    def is_uri_supported(self, uri):
        """
        Check if URI points to a valid .mp4 file.
        """
        if uri.scheme == "file":
            return uri.path.suffix.lower() == ".mp4"
        return False

    def read(self, uri, artifact, asset_manager):

        # run the probe
        results = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-of",
                "json",
                "-show_entries",
                "stream=width,height,r_frame_rate",
                str(uri.path),
            ],
            check=True,
            capture_output=True,
        )

        # get meta data
        json_data = json.loads(results.stdout)
        width = json_data["streams"][0]["width"]
        height = json_data["streams"][0]["height"]
        parts = json_data["streams"][0]["r_frame_rate"].split("/")
        frame_rate = float(parts[0]) / float(parts[1])

        # run the buffer extraction
        results = subprocess.run(
            [
                "ffmpeg",
                "-i",
                str(uri.path),
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgba",
                "-v",
                "error",
                "-",  # writes to std out
            ],
            check=True,
            capture_output=True,
        )
        rgba_buffer = results.stdout

        # get tensor
        tensor = np.frombuffer(
            rgba_buffer,
            dtype=np.uint8,
        )
        tensor = tensor.reshape(-1, height, width, 4)

        # assign
        tensor = np.ascontiguousarray(tensor / 255.0, dtype=np.float32)
        artifact.tensors = (tensor,)
        artifact.frame_rate = frame_rate

    def write(self, uri, artifact, asset_manager):

        # get tensor
        tensor = artifact.tensors[0]
        _, h, w, _ = tensor.shape
        frame_rate = artifact.frame_rate
        if frame_rate is None:
            raise RMTCException("No framerate")
        tensor = np.ascontiguousarray(np.clip(tensor, 0.0, 1.0) * 255, dtype=np.uint8)

        # use ffmpeg to write out with stdin as bytes
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgba",
                "-s",
                f"{w}x{h}",
                "-r",
                str(frame_rate),
                "-i",
                "-",  # takes input from stdin
                "-an",
                "-vf",
                "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(uri.path),
            ],
            input=tensor.tobytes(),
            check=True,
        )
