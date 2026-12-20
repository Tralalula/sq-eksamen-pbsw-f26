{ pkgs, ... }: {
  system.stateVersion = "26.05";
  boot.loader.grub.enable = false;
  boot.initrd.kernelModules = [ "9p" "9pnet_virtio" "virtio_pci" ];
  fileSystems."/" = { fsType = "tmpfs"; device = "tmpfs"; options = [ "size=6G" ]; };
  fileSystems."/nix/store" = {
    device = "store"; fsType = "9p"; neededForBoot = true;
    options = [ "trans=virtio" "version=9p2000.L" "ro" "msize=1048576" ];
  };
  fileSystems."/inputs" = {
    device = "input"; fsType = "9p";
    options = [ "trans=virtio" "version=9p2000.L" "ro" "msize=1048576" ];
  };
  nix.enable = false;
  networking.useDHCP = false;
  virtualisation.docker.enable = true;
  virtualisation.docker.daemon.settings.features.containerd-snapshotter = false;
  systemd.services.trial = {
    wantedBy = [ "multi-user.target" ];
    after = [ "docker.service" "inputs.mount" ];
    path = with pkgs; [ bash docker python3 nodejs_24 ffmpeg gnutar gzip iproute2 coreutils ];
    environment.LD_LIBRARY_PATH = pkgs.lib.makeLibraryPath [ pkgs.stdenv.cc.cc ];
    script = ''
      trap 'systemctl --no-block poweroff' EXIT
      mkdir /trial
      cd /trial
      export HOME=/root
      python3 /inputs/trial.py > /dev/ttyS1
    '';
    serviceConfig.StandardError = "journal+console";
  };
}
