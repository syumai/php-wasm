# Distribution review

Keep this checklist with the exact build, its notices and the source archive.
In the repository and WASI source archive, LICENSE contains the project's
MIT text. In the WASI, browser and Go artifact archives, LICENSE describes
the target and LICENSE.MIT contains the same MIT text.
Retain the copyright and permission notice
for the original php-wasm and go-php contributions. Third-party code,
generated representations of that code, fonts and data retain their own
terms. The MIT grant covers only the project's original contributions.

## Choose the matching materials

- WASI and wasm2go. Run `make go` in a clean checkout, then `make dist`,
  `make dist-go` and `make sources`. Keep the matching
  `build/php-wasi-sources.tar.gz` alongside the selected artifact. The
  source bundle contains checksum-verified upstream archives and the
  tracked build recipe. Extract it in an empty directory, run
  `tar xf recipe.tar`, then `make go`. Installing tools and downloading
  Go modules still require network access. Supply matching downstream
  changes, application code and rebuild instructions separately.
- Browser. Keep browser-notices/NOTICE.txt and the accompanying license
  files with php.wasm, loader.mjs and php.mjs. The browser module is a
  modified prebuilt artifact. Verify the exact PHP development revision
  and obtain its matching sources and Emscripten build inputs from
  [Playground](https://github.com/glassmonkey/php-playground/tree/ac012dee580d831af344d0c2288d9aeb80fab145)
  before redistribution. The WASI archive cannot rebuild it. Review
  steps 3–5 below for the bundled libraries and application.

## WASI and translated Go distributions

1. Include NOTICE.runtime.txt, NOTICE.php.txt and the corresponding LICENSE.*
   files. Preserve attribution, modification notices and disclaimers. The
   interpreter embeds ICU data and library code, even when the application
   never calls those extensions. A translation to Go still includes them.
2. GNU MP 6.3.0 uses the LGPL-3.0-or-later option here. Supply both the
   LGPL and GPL texts. Under [LGPLv3 section 4](https://www.gnu.org/licenses/lgpl-3.0.html#section4),
   the static build requires the applicable Minimal Corresponding Source
   and Corresponding Application Code in a form allowing recipients to
   rebuild with a modified library. Follow GPLv3 section 6 for delivery
   and supply installation information when required. If a program displays
   copyright notices, include the library notice and directions to the terms.
3. The WASI build links GNU libiconv 1.19 (LGPL 2.1 or later,
   LICENSE.libiconv). PHP also bundles libmbfl and libbcmath. Retain the file-level terms
   and the license texts supplied by PHP. Some headers refer to version 2.
   See [Library GPL v2](https://www.gnu.org/licenses/old-licenses/lgpl-2.0.html)
   and [LGPL 2.1 section 6](https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html#section6).
   Provide the library sources, changes and material needed to relink.
   Allow modification for the customer's own use and reverse engineering
   for debugging modifications to the libraries. Check downstream EULAs.
4. Make corresponding material available alongside downloads. Retain exact
   versions of the application, interpreter, build scripts, patches and
   dependencies. A text report or a link to a changing repository alone
   cannot recreate the application. Providing complete buildable source is
   one practical approach. For closed applications, review the relinkable
   object-code route with counsel before shipping.
5. Review application and dependency licenses separately. Include Go module
   notices, Composer packages, JS bundles, fonts, templates, images, data,
   container base layers and any other files actually delivered. Check
   their compatibility and any additional source or attribution duties.

## Rebuild with a changed library

Use the matching php-wasm and go-php commits, the pinned tools and an empty
build directory. In php-wasm, run the tool setup and build once. To substitute
GNU MP, rebuild the replacement for wasm32 WASI with the flags in
intl-gmp.sh and point the gmp directory in source.sh to its headers and
.libs/libgmp.a. To modify PHP's bundled libraries, apply the patch to
ext/mbstring/libmbfl or ext/bcmath/libbcmath in prepare.sh after entering
php-src. The PHP tree is extracted afresh each time.

Run `make go` in php-wasm, then `make sync gphp` in go-php.
Changes to the Wasm layout may require updating the function indices in
pack.py. Rebuild the application with this module using a local Go replace
directive or set GPHP_MODULE_DIR to the rebuilt go-php checkout when running
`gphp build`. Test the replacement and supply the exact commands and inputs
used for your application. Preserve these materials for each distributed
version.

This is an engineering checklist. Review the actual distribution and terms
with counsel when rights or obligations are uncertain.
