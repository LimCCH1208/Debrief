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

Files under `assets/agents/` are product identifiers used to help users match a
local Agent source with the corresponding project history. They are not covered
by a future debrief source-code license. Product names and marks remain property
of their respective owners; inclusion does not imply endorsement.

The current repository recovery history does not preserve a complete official
source URL and redistribution-terms record for every image. Therefore public
release is blocked until each file is either:

1. linked to an official source with reviewed usage terms;
2. replaced by a provider-neutral debrief source glyph; or
3. downloaded at runtime under terms accepted by the user instead of committed.

Do not copy these files into another project merely because this repository is
later assigned an open-source license.
