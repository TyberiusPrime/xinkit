import xin
import functools


@functools.cache
def get_aspera():
    return xin.nix(
        id="tools/aspera", flake="github:IMTMarburg/flakes?rev=9324f00a10b4d9477bf9d177d0c68478418d7290&dir=aspera-cli"
    )


@functools.cache
def aspera_ena_config():
    return xin.literal(
        id="tools/aspera/config.yaml",
        text=t"""
                config:
                  version: 4.30.0
                era:
                  url: ssh://fasp.sra.ebi.ac.uk:33001
                  username: era-fasp
                  ts:
                    target_rate_kbps: 300000
                """,
    )


def ena_download(ena_path: str):
    """
    Download from ENA using aspera. Slow startup.
    id will be downloads/ENA/path
    """
    with xin.under("downloads/ENA"):
        aspera = get_aspera()
        sh = xin.with_base(xin.CALLER)
        return sh.netbuild(
            ena_path,
            script=t"""
                    mkdir /tmp/HOME/.aspera/ascli/ -p
                    cp {aspera_ena_config()} /tmp/HOME/.aspera/ascli/config.yaml
                    cat /tmp/HOME/.aspera/ascli/config.yaml
                    KEY="$(dirname "$(command -v ascli)")/../share/aspera-cli/aspera_bypass_rsa.pem"
                    HOME=/tmp/HOME ascli server  \
                        --ssh-keys="$KEY" \
                        -Pera download "$1" \
                        --to-folder=. 
                     """,
            args=[ena_path],
            path=aspera,
        )
