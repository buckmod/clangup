# Map module dependencies to the build

Classify a file by its active module declaration after preprocessing. A global module
fragment (`module;`), a private module fragment (`module :private;`), and a partition
declaration (`module M:P;`) have different meanings. The extension or first occurrence of
`module` can mislead you.

## Standard library imports

For `import std;`, check that the selected toolchain supplies module sources and a
matching manifest such as `libc++.modules.json` or `libstdc++.modules.json`. CMake 4.5+
with Ninja and the Buckmod fork's Prelude module rules can discover these inputs
automatically. Inspect the scan and compile commands for the selected standard library
and language mode. Build a separate BMI for each incompatible configuration.

## Buck2 modules

Check how the workspace obtains its rules. In a Buckmod workspace the
project pins an executable DotSlash launcher from the
[fork releases](https://github.com/buckmod/buck2/releases). The fork provides
`cxx_module` and `cxx_module_binary` in Prelude. Call them directly from
BUCK files and through `native` in macros. Use the buck2-cpp skill for the
fork. An upstream workspace can load the independent
[rules_cppm](https://github.com/buckmod/rules_cppm) cell and use the
rules-cppm skill. Keep a single set of providers in a workspace.

In the [C++ starter](https://github.com/buckmod/buck2-cpp-starter) the root
selects toolchain rules and developer tools in `dev_deps`. Its `PACKAGE`
loads only local data and Prelude. The toolchains cell registers the
compiler and module tools. A consumer provides its own toolchains.
Build a locked checkout directly. After editing Git pins, run
`./buck2 mod resolve` and `./buck2 mod check`. Run `./buckmod sync` for missing
registry records. Check the BXL aliases in the root `.buckconfig`.

- Use one `cxx_module` per named module, including its primary interface, partitions, and
  implementations. If several named modules share a library and scan plan,
  use `modules = ["net", "net.http"]`. For one module, set `module` when
  the target and module names differ. List sources in
  `srcs` and private headers in `headers`. Use `cxx_module_binary` for applications that
  import modules.
- Put dependencies used by the target in `deps` and modules that consumers may import
  directly in `exported_deps`. Publish textual headers and macros through a regular
  `cxx_library`. Buck2 `visibility` controls which targets may depend on it.
- Clang uses scan results to decide which implementation partitions need BMIs. GCC emits a
  CMI for every partition. Inspect `reason`, `imports`, and `indirect` in `[plan]` and
  compare the actual commands in `[compilation-database]`. Keep separate entries for
  different configurations of the same source.

Use the starter's `cpp` commands with explicit root labels.

```sh
./buck2 build '//wire:wire[plan]' --show-output
./buck2 bxl compdb -m release -- --target root//app:app
./buck2 bxl impact -- --target root//app:app
```

Read the JSON `path` returned by each BXL command. Use the complete
compilation database with a compatible clangd. Add `--source-only true`
to the `compdb` arguments for editors such as clice that build their own
PCMs. Check references in unopened consumers before a project-wide rename.

## CMake and cmk

In CMake projects with named module scanning, organize sources according to the providers
reported by the scanner. See
[CMake's module guide](https://cmake.org/cmake/help/latest/manual/cmake-cxxmodules.7.html)
and
[file sets](https://cmake.org/cmake/help/latest/command/target_sources.html#file-sets).

| Declaration | Typical library target placement |
| --- | --- |
| `export module M;` or `export module M:P;` | Use `PUBLIC FILE_SET ... TYPE CXX_MODULES` for the library's public interface |
| `module M:P;` | Use `PRIVATE FILE_SET ... TYPE CXX_MODULES` even for an unimported implementation partition in a `.cc` file |
| `module M;` | Ordinary source with module scanning enabled |
| Consumer with only `import M;` | Ordinary source with scanning enabled and a link to the providing target |

Modules internal to an executable can use private file sets. A public interface cannot
depend on a partition available only in a private file set. Verify that the required
interfaces remain available during export, installation, and consumer BMI rebuilds. CMake
file-set visibility controls build inputs. C++ `export` controls language visibility.

When using
[cmk's CmkModules.cmake](https://github.com/buckmod/clangup/blob/main/docs/cmake/cxx-modules.md),
inspect the project's copy first. By default, a library exposes ordinary `.cppm` files
under `ROOT` and keeps `.cppm` files under `detail/` and implementation sources private.
Keep ordinary `main.cc` files, tests that only import modules, and `module M;` units
outside the discovery root. Add them explicitly as ordinary target sources. Check the
layout with `cmk modules check`.

The CMake and compiler combination determines whether an unimported partition produces a
BMI. Even when it can skip the BMI, the build still needs the scan, object file, and link
input.

## Existing APIs and build diagnostics

Use the same configuration for Clang semantic checks and compilation.
With CMake, `cmk check --syntax -c Debug src/` selects translation units from the
compilation database. With the Buckmod starter, use
`./buck2 build '//app:app[check]'` for the application. To include dependencies,
run `./buck2 bxl syntax -- --target root//app:app --deps true`
and inspect the returned list of failed targets. In the starter,
`./buck2 bxl ci -- --target root//app:app --deps true` also enforces
formatting and lint checks through its exit status.
Both build systems prepare imported BMIs. Build the application to verify linking.

- To preserve header consumers, include the original header in the global module fragment
  and selectively re-export names with `export using` after the module declaration. Check
  overloads, templates, operators, macros, and header configuration. Moving declarations
  into a named module can change the ABI and require rebuilding consumers. See
  [Clang's migration guide](https://clang.llvm.org/docs/StandardCPlusPlusModules.html).
- For a missing module, check source membership in the selected configuration, the owning
  target, the full scanned name, and allowed direct imports. For conflicting BMIs with the
  same name, trace static, shared, and CMake dependencies back to the producer. Check
  whether PIC and non-PIC variants reach the same translation unit.
- If compilation succeeds but linking fails, check that interface and partition objects
  reach the link, that the linker extracts the required archive members, and that shared
  libraries export the symbols. The compiler reads BMIs, but the linker needs objects.
  Avoid compiling the same implementation twice to supply missing symbols.
- For unexpected rebuilds, compare scan results and commands before and after the change.
  Look for implicit primary interface imports, global flag changes, missing generated
  header dependencies, or macros that change imports. Preserve the original build tree for
  comparison and test a clean build separately.
