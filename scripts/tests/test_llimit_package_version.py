import pathlib
import platform
import shutil
import subprocess
import tempfile
import unittest
import importlib.util
import json
import os
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("stamp_llimit_version", ROOT / "scripts/stamp-llimit-version.py")
STAMP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(STAMP)
CI_PACKAGE_VERSION = "0.0.0~ci"


class PackageVersionTests(unittest.TestCase):
    def test_stamp_accepts_ci_version_and_preserves_release_versions(self):
        source = 'public enum LLimitdInfo {\n  public static let version = "1.0.1"\n}\n'
        for version in [CI_PACKAGE_VERSION, "1.0.1", "2.3.4", "2.3.4-rc.1"]:
            self.assertEqual(STAMP.stamped(source, version), source.replace("1.0.1", version))
        with self.assertRaises(ValueError):
            STAMP.stamped(source, "0.0.0~unexpected")

    @unittest.skipUnless(shutil.which("dpkg-deb") and shutil.which("rpmbuild"), "packaging tools unavailable")
    def test_static_ci_stamps_before_build_and_packages_matching_version(self):
        job = (ROOT / ".github/workflows/linux-packages.yml").read_text()
        version = re.search(r"echo 'VERSION=([^']+)'", job)
        self.assertIsNotNone(version, "Static CI needs one declared package version")
        self.assertEqual(version[1], CI_PACKAGE_VERSION)
        stamp = re.search(r'- name: Stamp llimit version\n.*\n\s+run: ([^\n]+)', job)
        build = re.search(r'- name: Build static llimit binary\n.*\n\s+run: ([^\n]+)', job)
        package = re.search(r'- name: Build packages\n.*\n\s+run: ([^\n]+)', job)
        self.assertIsNotNone(stamp, "Stamp the CI version before compiling")
        self.assertIsNotNone(build)
        self.assertIsNotNone(package)
        self.assertLess(stamp.start(), build.start())
        self.assertLess(build.start(), package.start())
        self.assertIn('"$VERSION"', package[1])
        self.assertIn('both', package[1])
        arch = platform.machine()
        deb_arch = {"x86_64": "amd64", "aarch64": "arm64"}[arch]

        # Run the workflow's stamp/package commands on an isolated prebuilt fixture.
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            (root / "scripts").mkdir()
            shutil.copyfile(ROOT / "scripts/stamp-llimit-version.py", root / "scripts/stamp-llimit-version.py")
            core = root / "Packages/LLimitd/Sources/LLimitdCore"
            core.mkdir(parents=True)
            source = 'public enum LLimitdInfo {\n  public static let version = "1.0.1"\n}\n'
            (core / "Version.swift").write_text(source)
            environment = dict(os.environ, VERSION=version[1], GITHUB_WORKSPACE=str(root))
            stamped = subprocess.run(["bash", "-c", stamp[1]], cwd=root, env=environment,
                                     capture_output=True, text=True, timeout=15)
            self.assertEqual(stamped.returncode, 0, stamped.stderr)
            self.assertEqual((core / "Version.swift").read_text(), source.replace("1.0.1", CI_PACKAGE_VERSION))
            checked = subprocess.run([sys.executable, str(root / "scripts/stamp-llimit-version.py"), CI_PACKAGE_VERSION, "--check"],
                                     capture_output=True, text=True, timeout=15)
            self.assertEqual(checked.returncode, 0, checked.stderr)

            packaging = root / "Packages/LLimitd/packaging"
            packaging.mkdir()
            for name in ["build-linux.sh", "llimit.spec"]:
                shutil.copy(ROOT / "Packages/LLimitd/packaging" / name, packaging / name)
            for name in ["systemd", "tray", "examples"]:
                shutil.copytree(ROOT / "Packages/LLimitd" / name, root / "Packages/LLimitd" / name)
            shutil.copyfile(ROOT / "Packages/LLimitd/README.md", root / "Packages/LLimitd/README.md")
            binary = root / f"Packages/LLimitd/.build/{arch}-swift-linux-musl/release/llimit"
            binary.parent.mkdir(parents=True)
            binary.write_text(f'#!/bin/sh\nprintf "llimit {version[1]} (LLimitd, QuotaCore)\\n"\n')
            binary.chmod(0o755)

            # Packaging writes license notices: give it the generators, their inputs,
            # and a stand-in Swift toolchain and static SDK SBOM that match notices.json.
            shutil.copyfile(ROOT / "LICENSE", root / "LICENSE")
            for name in ["swiftpm-notices.py", "deb-copyright.py", "static-runtime-notices.py"]:
                shutil.copyfile(ROOT / "scripts" / name, root / "scripts" / name)
            shutil.copytree(ROOT / "Packages/LLimitd/packaging/licenses", packaging / "licenses")
            notices = json.loads((packaging / "licenses/notices.json").read_text())
            sbom = [{"name": name, "versionInfo": "0"} for name in notices["spdx_sbom"]["skip"]]
            sbom += [{"name": c["sbom_name"], "versionInfo": c["version"]}
                     for c in notices["components"] if "sbom_name" in c]
            swift_versions = [c["version"] for c in notices["components"] if c.get("sbom_name") == "swift"]
            self.assertTrue(swift_versions, "notices.json must list the static SDK's swift component")
            swift_tag = "swift-" + swift_versions[0]
            home = root / "home"
            bundle = home / ".swiftpm/swift-sdks" / f"{swift_tag}_static-linux-0.0.1.artifactbundle"
            bundle.mkdir(parents=True)
            (bundle / "sbom.spdx.json").write_text(json.dumps({"packages": sbom}, indent=2))
            toolchain = root / "toolchain/usr"
            (toolchain / "lib/swift").mkdir(parents=True)
            (toolchain / "share/swift").mkdir(parents=True)
            (toolchain / "share/swift/LICENSE.txt").write_text("Stand-in Swift license, Runtime Library Exception\n")
            (toolchain / "bin").mkdir()
            target_info = json.dumps({"compilerVersion": f"Swift version stand-in ({swift_tag})",
                                      "paths": {"runtimeResourcePath": str(toolchain / "lib/swift")}})
            (toolchain / "bin/swift").write_text(f"#!/bin/sh\ncat <<'EOF'\n{target_info}\nEOF\n")
            (toolchain / "bin/swift").chmod(0o755)
            environment.update(HOME=str(home), PATH=f"{toolchain / 'bin'}{os.pathsep}{os.environ['PATH']}")

            packaged = subprocess.run(["bash", "-c", package[1]], cwd=root, env=environment,
                                      capture_output=True, text=True, timeout=15)
            self.assertEqual(packaged.returncode, 0, packaged.stderr)
            artifact = root / f"dist/llimit_{CI_PACKAGE_VERSION}_{deb_arch}.deb"
            result = subprocess.run(["dpkg-deb", "-f", str(artifact), "Version"], capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), CI_PACKAGE_VERSION)
            contents = subprocess.run(["dpkg-deb", "-c", str(artifact)], capture_output=True, text=True, timeout=15)
            self.assertEqual(contents.returncode, 0, contents.stderr)
            for name in ["copyright", "Third-Party-Notices.txt"]:
                self.assertIn(f"./usr/share/doc/llimit/{name}", contents.stdout)

            rpm = artifact.parent / f"llimit-{CI_PACKAGE_VERSION}-1.{arch}.rpm"
            self.assertEqual(subprocess.check_output(
                ["rpm", "-qp", "--qf", "%{VERSION}.%{ARCH}", rpm], text=True
            ), f"{CI_PACKAGE_VERSION}.{arch}")

            # Bash expands an unescaped tilde to $HOME in substitutions.
            # RPM must see the prerelease separator while llimit keeps the dash.
            binary.write_text('#!/bin/sh\necho "llimit 2.3.4-rc.1"\n')
            environment["VERSION"] = "2.3.4-rc.1"
            subprocess.run(["bash", "-c", package[1]], cwd=root, env=environment,
                           capture_output=True, text=True, timeout=15, check=True)
            self.assertTrue((artifact.parent / f"llimit-2.3.4~rc.1-1.{arch}.rpm").is_file())

    def test_stamp_updates_only_one_version_declaration(self):
        source = 'public enum LLimitdInfo {\n  public static let version = "1.0.1"\n}\n'
        self.assertEqual(STAMP.stamped(source, "2.3.4"), source.replace("1.0.1", "2.3.4"))
        with self.assertRaises(ValueError):
            STAMP.stamped(source, '"bad"')
        with self.assertRaises(ValueError):
            STAMP.stamped(source + source, "2.3.4")

    @unittest.skipUnless(shutil.which("dpkg-deb"), "dpkg-deb unavailable")
    def test_package_rejects_binary_with_another_version(self):
        with tempfile.TemporaryDirectory() as directory:
            binary = pathlib.Path(directory) / "llimit"
            binary.write_text('#!/bin/sh\nprintf "llimit 1.0.1 (LLimitd, QuotaCore)\\n"\n')
            binary.chmod(0o755)
            result = subprocess.run(
                ["bash", str(ROOT / "Packages/LLimitd/packaging/build-deb.sh"), "9.9.9", str(binary), directory],
                capture_output=True, text=True, timeout=15,
            )
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn("does not match", result.stderr)
            self.assertFalse(list(pathlib.Path(directory).glob("*.deb")))


if __name__ == "__main__":
    unittest.main()
