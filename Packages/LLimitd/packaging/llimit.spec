Name:           llimit
Version:        %{llimit_version}
Release:        1
Summary:        LLM subscription quota tracking for Linux status bars
License:        Unlicense AND (Apache-2.0 WITH Swift-exception) AND Unicode-3.0 AND curl AND OpenSSL AND ISC AND MIT AND Zlib AND BSD-3-Clause
URL:            https://github.com/L-K-M/LLimit
Requires:       ca-certificates
Suggests:       python3-gobject
Suggests:       gobject-introspection
Suggests:       libappindicator-gtk3

%description
Track remaining LLM subscription quota with a CLI, a refresh daemon,
systemd user units, status bar examples and an optional tray icon.
For the tray on Fedora, install python3-gobject, gobject-introspection
and libappindicator-gtk3.

%install
mkdir -p "%{buildroot}"
cp -a "%{_topdir}/../payload/usr" "%{buildroot}/"

%files
/usr/bin/llimit
/usr/bin/llimit-tray
/usr/lib/systemd/user/llimit*.service
/usr/lib/systemd/user/llimit-refresh.timer
/usr/share/llimit
%dir /usr/share/doc/llimit
%doc /usr/share/doc/llimit/README.md
%license /usr/share/doc/llimit/copyright
%license /usr/share/doc/llimit/Third-Party-Notices.txt
