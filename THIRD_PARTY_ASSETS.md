# Third-party assets

The debrief source tree contains two different asset classes. They must not be
treated as if they share one license.

## Redistributable dependencies

- `assets/fonts/ark-pixel-16px-proportional-zh_cn.ttf` is distributed under the
  SIL Open Font License 1.1 in `assets/fonts/OFL.txt`.
- `assets/icons/*.svg` are Lucide icons; the bundled license is
  `assets/icons/LICENSE.lucide.txt`.
- `assets/app_icon.png` is debrief project artwork.

## Provider brand identifiers

debrief does not distribute third-party Agent logos. At runtime it may read an
icon from an Agent application already installed by the user. This is a local
recognition aid only; the image is copied into debrief's private cache and is
never uploaded or added to an exported project.

When an installed application does not expose a usable icon, debrief displays
its own provider-neutral pixel title. Product names and marks remain property
of their respective owners; recognition in debrief does not imply endorsement.
