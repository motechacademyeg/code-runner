# Mo Tech Academy code runner: C# (.NET 8) + GDScript (Godot 4) in one small service.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 \
    DOTNET_ROOT=/usr/share/dotnet PATH=/usr/share/dotnet:$PATH \
    DEBIAN_FRONTEND=noninteractive

# Shared libs Godot links against even in --headless mode
RUN apt-get update && apt-get install -y --no-install-recommends \
      curl ca-certificates unzip libfontconfig1 libfreetype6 libx11-6 libxcursor1 \
      libxinerama1 libxrandr2 libxi6 libgl1 libglx-mesa0 libasound2 libpulse0 \
    && apt-get install -y --no-install-recommends \
      "$(apt-cache search --names-only '^libicu[0-9]+$' | awk '{print $1}' | sort -V | tail -1)" \
    && rm -rf /var/lib/apt/lists/*

# .NET 8 SDK (gives us csc + the .NET 8 reference assemblies; no MSBuild needed at run time)
RUN curl -sSL https://dot.net/v1/dotnet-install.sh -o /tmp/di.sh \
    && bash /tmp/di.sh --channel 8.0 --install-dir /usr/share/dotnet \
    && rm /tmp/di.sh && ln -sf /usr/share/dotnet/dotnet /usr/local/bin/dotnet

# Godot 4 official Linux build, used with --headless
ARG GODOT_VERSION=4.7.2
RUN curl -sSL -o /tmp/godot.zip \
      "https://github.com/godotengine/godot/releases/download/${GODOT_VERSION}-stable/Godot_v${GODOT_VERSION}-stable_linux.x86_64.zip" \
    && python -c "import zipfile;zipfile.ZipFile('/tmp/godot.zip').extractall('/opt/godot')" \
    && rm /tmp/godot.zip \
    && mv /opt/godot/Godot_v${GODOT_VERSION}-stable_linux.x86_64 /opt/godot/godot \
    && chmod +x /opt/godot/godot

# GDScript project template, pre-imported so each run starts instantly
RUN mkdir -p /opt/gd-template
COPY gd-project.godot /opt/gd-template/project.godot
COPY gd-runner.tscn /opt/gd-template/runner.tscn
COPY gd-runner.gd /opt/gd-template/runner.gd
COPY gd-user.gd /opt/gd-template/user.gd
RUN /opt/godot/godot --headless --path /opt/gd-template --quit-after 1 || true

COPY server.py /app/server.py
ENV PORT=10000 RUN_TIMEOUT=8 COMPILE_TIMEOUT=20 MAX_CONCURRENCY=2
EXPOSE 10000
CMD ["python", "/app/server.py"]
