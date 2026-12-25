"""Additional legal notices embedded in the pinned SDL trees."""
from hashlib import sha256


# One-based inclusive line ranges. Keep the original bytes, including the
# copyright and permission text, without redistributing source code. Identical
# notices (e.g. Sun's throughout libm) need just one representative copy.
COMMON = {
    "src/video/yuv2rgb/LICENSE": (1, None),
    "src/hidapi/LICENSE-orig.txt": (1, None),
    "src/events/imKStoUCS.c": (1, 25),
    "src/events/imKStoUCS.h": (4, 28),
    "src/video/x11/edid-parse.c": (1, 23),
    "src/video/khronos/KHR/khrplatform.h": (4, 25),
    "src/video/khronos/EGL/egl.h": (8, 18),
    "src/video/khronos/vulkan/vk_platform.h": (4, 8),
    "src/video/khronos/vulkan/vulkan_core.h": (4, 8),
}
EXTRA = {
    2: {
        "include/SDL_opengl.h": (36, 59),
        "include/SDL_opengl_glext.h": (12, 20),
        "src/libm/e_atan2.c": (1, 10),
        "src/render/software/SDL_rotate.c": (1, 30),
        "src/stdlib/SDL_qsort.c": (115, 136),
        "src/video/arm/pixman-arm-asm.h": (1, 25),
        "src/video/arm/pixman-arm-neon-asm.S": (1, 44),
        "src/video/arm/pixman-arm-simd-asm.S": (1, 19),
        "src/video/arm/pixman-arm-simd-asm.h": (1, 20),
    },
    3: {
        "include/SDL3/SDL_opengl.h": (36, 59),
        "include/SDL3/SDL_opengl_glext.h": (12, 20),
        "src/libm/e_atan2.c": (2, 11),
        "src/video/SDL_rotate.c": (1, 30),
        "src/stdlib/SDL_qsort.c": (100, 121),
        "src/filesystem/unix/SDL_sysfilesystem.c": (337, 364),
        "src/video/x11/xsettings-client.c": (1, 23),
        "src/video/directx/d3d12.h": (1, 6),
        "src/video/openvr/openvr_capi.h": (1, 29),
        "src/video/stb_image.h": (8230, 8270),
        "src/video/miniz.h": (5074, 5099),
    },
}
DIGESTS = {
    2: "647a44c333648f8b93fd03887c9d7821733095f8b2b29b19b774a5a62fc6a821",
    3: "1cdc640dd7be0539041dd360e88f1e03d60a9f919c49d8f027b8199611aa754f",
}


def collect(root, version):
    sections = []
    for path, (start, end) in {**COMMON, **EXTRA[version]}.items():
        lines = (root / path).read_bytes().splitlines(keepends=True)
        sections.append(f"SDL{version} / {path}\n\n".encode() + b"".join(lines[start - 1:end]))
    result = b"\n\n".join(sections)
    if sha256(result).hexdigest() != DIGESTS[version]:
        raise ValueError(f"Review embedded SDL{version} notices against the pinned sources")
    return result
