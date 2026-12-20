{
  inputs.nixpkgs.url = "https://releases.nixos.org/nixos/26.05/nixos-26.05.16147.048a61b1bf7f/nixexprs.tar.xz";
  outputs = { self, nixpkgs }:
    let pkgs = nixpkgs.legacyPackages.x86_64-linux;
    in {
      packages.x86_64-linux = {
        python = pkgs.python3;
        media = pkgs.ffmpeg.bin;
      };
    };
}
