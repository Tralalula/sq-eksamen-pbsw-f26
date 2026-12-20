{
  inputs.nixpkgs.url = "https://releases.nixos.org/nixos/26.05/nixos-26.05.16147.048a61b1bf7f/nixexprs.tar.xz";
  outputs = { self, nixpkgs }:
    let
      system = "x86_64-linux";
      pkgs = nixpkgs.legacyPackages.${system};
      os = nixpkgs.lib.nixosSystem {
        inherit system;
        modules = [ ./guest.nix ];
      };
      top = os.config.system.build.toplevel;
    in {
      packages.${system}.default = pkgs.writeShellScript "sq-guest" ''
        exec ${pkgs.qemu_kvm}/bin/qemu-system-x86_64 \
          -enable-kvm -cpu host -smp 2 -m 8192 -nodefaults -display none -nic none \
          -no-reboot -monitor none -serial stdio -serial file:result \
          -virtfs local,path=/nix/store,mount_tag=store,security_model=none,readonly=on \
          -virtfs local,path="$PWD/input",mount_tag=input,security_model=none,readonly=on \
          -kernel ${top}/kernel -initrd ${top}/initrd \
          -append "init=${top}/init console=ttyS0 panic=1 ${toString os.config.boot.kernelParams}"
      '';
    };
}
