#!/usr/bin/env python3
"""
给 TriviumDB 打 musl ABI 兼容补丁（幂等）。

背景：libc crate 只给 gnu 目标导出 statx / STATX_* / XFS_SUPER_MAGIC，
musl 目标下源码编译直接报 E0425。这里按 Linux uapi（statx(2) 手册）补一份
结构定义，行为与 gnu 路径完全一致——不是禁用 Direct I/O 对齐检测。

用法： python3 patch-triviumdb-musl.py <仓库根目录>
"""

import sys
import pathlib

MARK = "// >>> musl statx ABI 补丁（vcp-build） >>>"

SHIM = r"""
// >>> musl statx ABI 补丁（vcp-build） >>>
// libc crate 在 musl 目标下不导出 statx / STATX_* / XFS_SUPER_MAGIC。
// 这里按 Linux uapi 定义（man 2 statx）补一份等价结构，仅补 ABI，不改逻辑。
#[cfg(all(target_os = "linux", not(target_env = "musl")))]
mod abi {
    pub use libc::{statx, STATX_BASIC_STATS, STATX_DIOALIGN, XFS_SUPER_MAGIC};
}

#[cfg(all(target_os = "linux", target_env = "musl"))]
mod abi {
    #[repr(C)]
    #[derive(Default, Clone, Copy)]
    pub struct statx_timestamp {
        pub tv_sec: i64,
        pub tv_nsec: u32,
        pub __reserved: i32,
    }

    #[repr(C)]
    #[derive(Clone, Copy)]
    pub struct statx {
        pub stx_mask: u32,
        pub stx_blksize: u32,
        pub stx_attributes: u64,
        pub stx_nlink: u32,
        pub stx_uid: u32,
        pub stx_gid: u32,
        pub stx_mode: u16,
        pub __spare0: u16,
        pub stx_ino: u64,
        pub stx_size: u64,
        pub stx_blocks: u64,
        pub stx_attributes_mask: u64,
        pub stx_atime: statx_timestamp,
        pub stx_btime: statx_timestamp,
        pub stx_ctime: statx_timestamp,
        pub stx_mtime: statx_timestamp,
        pub stx_rdev_major: u32,
        pub stx_rdev_minor: u32,
        pub stx_dev_major: u32,
        pub stx_dev_minor: u32,
        pub stx_mnt_id: u64,
        pub stx_dio_mem_align: u32,
        pub stx_dio_offset_align: u32,
        pub stx_subvol: u64,
        pub stx_atomic_write_unit_min: u32,
        pub stx_atomic_write_unit_max: u32,
        pub stx_atomic_write_segments_max: u32,
        pub stx_dio_read_offset_align: u32,
        pub stx_atomic_write_unit_max_opt: u32,
        pub __spare3: [u8; 68],
    }

    // 内核写满 256 字节，尺寸不一致会造成栈越界。
    const _: () = assert!(core::mem::size_of::<statx>() == 256);
    const _: () = assert!(core::mem::offset_of!(statx, stx_mask) == 0);
    const _: () = assert!(core::mem::offset_of!(statx, stx_blksize) == 4);
    const _: () = assert!(core::mem::offset_of!(statx, stx_ino) == 32);
    const _: () = assert!(core::mem::offset_of!(statx, stx_atime) == 64);
    const _: () = assert!(core::mem::offset_of!(statx, stx_rdev_major) == 128);
    const _: () = assert!(core::mem::offset_of!(statx, stx_mnt_id) == 144);
    const _: () = assert!(core::mem::offset_of!(statx, stx_dio_mem_align) == 152);
    const _: () = assert!(core::mem::offset_of!(statx, stx_dio_offset_align) == 156);
    const _: () = assert!(core::mem::offset_of!(statx, stx_subvol) == 160);

    pub const STATX_BASIC_STATS: u32 = 0x7ff;
    pub const STATX_DIOALIGN: u32 = 0x2000;
    pub const XFS_SUPER_MAGIC: libc::c_long = 0x58465342;
}

// <<< musl statx ABI 补丁 <<<
"""

ANCHOR = "use std::{fs::File, io};"

REPLACEMENTS = [
    ("libc::statx", "abi::statx"),
    ("libc::STATX_DIOALIGN", "abi::STATX_DIOALIGN"),
    ("libc::STATX_BASIC_STATS", "abi::STATX_BASIC_STATS"),
    ("fs.f_type != libc::XFS_SUPER_MAGIC", "(fs.f_type as u64) != (abi::XFS_SUPER_MAGIC as u64)"),
]


def main() -> int:
    root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    # 仓库里可能有多份 alignment.rs：主库 + migration-source crate。
    # build:tdb-migrator 编译的是 crates/triviumdb-migrate/source 那份，两份都要打。
    candidates = [
        root / "src" / "storage" / "quiver_io" / "alignment.rs",
        root / "crates" / "triviumdb-migrate" / "source" / "src" / "storage" / "quiver_io" / "alignment.rs",
    ]
    patched = 0
    for target in candidates:
        if not target.exists():
            print(f"[skip] 不存在 {target}")
            continue
        text = target.read_text(encoding="utf-8")
        if MARK in text:
            print(f"[skip] 已打过补丁 {target}")
            continue
        if ANCHOR not in text:
            print(f"[FATAL] 找不到锚点 {target}")
            return 1
        text = text.replace(ANCHOR, ANCHOR + "\n" + SHIM.strip("\n") + "\n", 1)
        for old, new in REPLACEMENTS:
            if old not in text:
                print(f"[warn] {target} 未出现 {old}")
                continue
            text = text.replace(old, new)
        target.write_text(text, encoding="utf-8")
        print(f"[ok] 已写入 musl statx ABI 补丁: {target}")
        patched += 1
    if patched == 0:
        print("[FATAL] 没有任何文件被补丁")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
