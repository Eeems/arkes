# Development Guide

This document covers the development workflow, build commands, and project conventions for contributors to the Arkēs project.

## Project Structure

- Container variants in `variants/` with templates in `templates/`
- Overlays in `overlay/` for filesystem modifications
- Commands in `make/` directory with automatic discovery
- Final variant image is generated with `variant.Containerfile`
- Base variant uses `rootfs.Containerfile` for its base rootfs
## Build Commands

- `./make.py check` - Run linting, formatting, and type checking (use `--fix` to auto-fix)
- `./make.py build <variant>` - Build container image(s) for specific variant
- `./make.py workflow` - Regenerate GitHub workflow file after changes to make/workflow.py
- `./make.py scan <variant>` - Security scan with Trivy
- `./make.py add-command <name>` - Create new commands from template
- `./make.py config -p` - Show dependency chain and template mappings
- `./make.py iso <variant>` - Build ISO locally for testing
- `./make.py test <iso>` - Test built ISO
- No separate test framework - use `./make.py check` for validation

Website in the `web` folder has its own makefile that will generate the site if you run `make` or `make prod` from inside the `web` folder.

## Development Workflow

- After modifying workflow-related files, always run `./make.py workflow` and commit changes
- For current dependency chain and template mappings, run `./make.py config -p`
- Never use protected variant names "check" or "rootfs" for custom variants
- Never use a `-` in a variant name, as this indicates that a template was applied to a variant to create a new variant.
- Update `.containerignore` when adding build artifacts that shouldn't be in containers

## Template System

Templates create variant combinations using `-` separator:
- `atomic-nvidia` = atomic variant + nvidia template
- `eeems-system76` = eeems variant + system76 template
- Templates are defined in `templates/` directory
- Template metadata in Containerfile headers: `# x-templates=nvidia,system76`

## ISO Builds

- ISO builds use separate workflow: `.github/workflows/iso.yaml`
- Use `./make.py iso <variant>` for local ISO building
- ISO-specific modifications go in specific overlay locations
- Not all container modifications apply to ISO builds
- Use `./make.py test <iso>` for testing a build iso

### ISO-Specific Modification Locations

#### Variant-Agnostic ISO Modifications
- `overlay/base/etc/system/Isofile` - Base ISO Dockerfile for all variants
- `overlay/base/usr/lib/system/setup_live_user` - Live user setup script
- `overlay/base/usr/lib/system/create_live_bootloader` - Bootloader creation
- `overlay/base/usr/lib/system/setup_live_user.d/` - Scripts run during live user setup
- `overlay/base/usr/lib/system/validate.d/` - Scripts run during iso test

#### Variant-Specific ISO Modifications
- `overlay/{variant}/usr/lib/system/setup_live_user.d/` - Variant-specific live user setup
  - Example: `overlay/gnome/usr/lib/system/setup_live_user.d/01-gdm` for GDM autologin
  - Example: `overlay/kde/usr/lib/system/setup_live_user.d/01-sddm` for SDDM autologin
- `overlay/{variant}/usr/lib/system/validate.d/` - Variant specific iso test scripts

#### Important Notes
- ISO modifications are separate from container overlay modifications
- ISO-specific packages are installed in `overlay/base/etc/system/Isofile`
- Desktop environment autologin is configured via `setup_live_user.d/` scripts

## Adding New Commands

- Use `./make.py add-command <name>` to create new commands from template
- Commands are automatically discovered after creation
- New command will be available as `./make.py <name>`
- Edit the generated file to implement your command logic
- Test with `./make.py <name> --help` and validate with `./make.py check`