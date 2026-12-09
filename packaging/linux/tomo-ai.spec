%define __brp_check_rpaths %{nil}

Name:           tomo-ai
Version:        0.4.0
Release:        1%{?dist}
Summary:        Tomo AI - Assistente local de RPG com RAG isolado por conversa
License:        MIT
URL:            https://github.com/FredsonArthur/tomo-ai
BuildArch:      x86_64

%description
Aplicativo desktop em PySide6 para RPG de mesa com suporte a Ollama local
e base vetorial isolada por conversa.

%install
mkdir -p %{buildroot}/opt/tomo-ai
mkdir -p %{buildroot}/usr/bin
mkdir -p %{buildroot}/usr/share/applications
mkdir -p %{buildroot}/usr/share/icons/hicolor/512x512/apps

cp -a %{_sourcedir}/dist/tomo-ai/* %{buildroot}/opt/tomo-ai/
ln -sf /opt/tomo-ai/tomo-ai %{buildroot}/usr/bin/tomo-ai
install -m 0644 %{_sourcedir}/packaging/linux/tomo-ai.desktop %{buildroot}/usr/share/applications/tomo-ai.desktop
install -m 0644 %{_sourcedir}/assets/logo.png %{buildroot}/usr/share/icons/hicolor/512x512/apps/tomo-ai.png

%files
/opt/tomo-ai
/usr/bin/tomo-ai
/usr/share/applications/tomo-ai.desktop
/usr/share/icons/hicolor/512x512/apps/tomo-ai.png

%changelog
* Tue Dec 08 2026 Fredson Arthur <fredson@example.com> - 0.4.0-1
- Versão 0.4.0 do Tomo AI com RAG isolado por chat, logo e empacotamento desktop.