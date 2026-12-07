# Arkēs

Arkēs is an atomic, immutable Arch Linux distribution built through a container-based build system. This glossary covers the build-system concepts used throughout the repository.

## Language

**Atomic**:
An immutable filesystem property where the root filesystem is mounted read-only and updates are applied as complete, replaceable images rather than in-place mutations.
_Avoid_: immutable (as a synonym — this is a specific implementation strategy)

**Base**:
The foundational **Variant** (`variants/base.Containerfile`) that extends **Rootfs** and provides essential system tools. All other variants depend on it directly or transitively.
_Avoid_: rootfs, foundation, base image

**Overlay**:
A directory tree (`overlay/{variant}/`) whose contents are copied into the built image at a specific layer. Holds configuration files, systemd units, scripts, and any other filesystem modifications for a **Variant** or **Template**.
_Avoid_: layer, filesystem patch, config overlay

**Package Layer**:
The script `/usr/lib/system/package_layer` invoked during build to install pacman and AUR packages with proper deduplication and cleanup. It is the single supported way to add packages in a **Variant** or **Template**.
_Avoid_: package install, pacman wrapper, install script

**Rootfs**:
The minimal, archived root filesystem produced by the `rootfs` build stage (`rootfs.Containerfile`). It contains only the base Arch installation, mirrored at a fixed date, and the `dockerfile2llbjson` tool. Every **Variant** ultimately derives from this filesystem.
_Avoid_: base, base image, root filesystem

**Set Variant**:
The script `/usr/lib/system/set_variant` run as the final step of every **Variant** build. It writes `/usr/lib/os-release` with the correct `VARIANT` and `VARIANT_ID` values and applies any variant-specific finalization.
_Avoid_: variant finalize, os-release writer

**Subvariant**:
A **Variant** created by applying one or more **Templates** to a parent **Variant**, indicated by a `-` separator in the name (e.g., `atomic-nvidia`, `eeems-system76`). The build system generates these automatically from `# x-templates=` metadata.
_Avoid_: derived variant, template variant, child variant

**Template**:
A reusable build fragment (`templates/{name}.Containerfile`) that adds packages, configuration, or both. Templates are never built standalone; they are composed onto a **Variant** to produce a **Subvariant**.
_Avoid_: mixin, plugin, addon, template variant

**Variant**:
A named build configuration (`variants/{name}.Containerfile`) that declares `# x-depends=` (parent), optional `# x-templates=`, packages to install, and an overlay directory. Variants are the primary user-facing build targets.
_Avoid_: image, flavor, edition, profile

**ISO**:
A bootable live-CD image produced by the ISO workflow (`.github/workflows/iso.yaml` and `./make.py iso`). It uses a separate `Isofile` and variant-specific scripts under `overlay/{variant}/usr/lib/system/setup_live_user.d/` and `validate.d/`. ISO builds share **Variant** packages but have a distinct build graph.
_Avoid_: live CD, installer, bootable image