{ pkgs, ... }: {
  imports = [ ./base.nix ];
  systemd.services.trial = {
    path = with pkgs; [ util-linux lvm2 kmod systemd toxiproxy ];
    environment.SQ_FAKE = "${pkgs.libfaketime}/lib/faketime/libfaketime.so.1";
  };
}
