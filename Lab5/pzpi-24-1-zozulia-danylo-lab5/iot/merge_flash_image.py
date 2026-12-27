"""Write a full flash image for the Wokwi simulator: bootloader, partition table and program.

The simulator given only firmware.bin uses its own partition table without a file system partition,
so LittleFS cannot be mounted. The full image keeps the partitions of no_ota.csv.
"""

Import("env")  # noqa: F821 - provided by PlatformIO


def merge_flash_image(source, target, env):
    image = env.subst("$BUILD_DIR/flash_image.bin")
    parts = []
    for offset, path in env["FLASH_EXTRA_IMAGES"]:
        parts += [offset, env.subst(path)]
    parts += [env.subst("$ESP32_APP_OFFSET"), str(target[0])]
    command = ["$PYTHONEXE", "$OBJCOPY", "--chip", "esp32", "merge_bin", "-o", image,
               "--flash_mode", "dio", "--flash_size", "4MB", *parts]
    env.Execute(" ".join(f'"{item}"' for item in command))


env.AddPostAction("$BUILD_DIR/${PROGNAME}.bin", merge_flash_image)  # noqa: F821
