# t3os on Fedora Server 45

This experimental [t3os fork](https://github.com/EinarElen/t3os) turns a spare x86-64 PC
into a headless machine for Claude Code, Codex and T3 Code. It keeps the SSH, Tailscale,
agent desktop and storage tools from [upstream](https://github.com/pingdotgg/t3os).
The fork started from upstream Alpha Release 0.0.9. The default branch is `fedora`. The `main` branch contains the original Ubuntu code.

**Use a disposable machine.** Installation partitions an internal disk. Back up your
data and disconnect every drive you want to keep. Agents get passwordless sudo and
can access accounts on the PC. Read [Security](docs/security.md) first.

## Start

Clone this branch on a Mac or Linux setup computer.

```sh
git clone --branch fedora https://github.com/EinarElen/t3os.git ~/t3os-fedora
cd ~/t3os-fedora
```

To start with a coding agent, paste this prompt.

```text
Set up the Fedora fork of t3os. If ~/t3os-fedora is absent, run
git clone --branch fedora https://github.com/EinarElen/t3os.git ~/t3os-fedora
Follow ~/t3os-fedora/setup/PLAYBOOK.md from that checkout.
```

Ask your coding agent to follow [the setup playbook](setup/PLAYBOOK.md) in this checkout,
or [set up by hand](docs/setup-by-hand.md). Use an 8 GB or larger USB drive.
The [installer reference](stick/README.md) lists configuration options.

The builder verifies the Fedora Server 45 x86-64 DVD against a pinned SHA-256, adds
your configuration and creates a private ISO. Keep the ISO and USB drive secure.
They contain the SSH host key and any Wi-Fi or Tailscale credentials you supply.

## What changes on Fedora

- Anaconda installs from the DVD using Kickstart. The default menu entry checks for
  blank disks. The ERASE entry requires a single internal disk and destroys its contents.
- Fedora supplies the kernel and firmware. SELinux stays enforcing. NetworkManager
  handles Ethernet and Wi-Fi. The t3os nftables firewall replaces firewalld.
- First boot needs internet access to install RPMs and agent tools. DNF handles
  security updates. The desktop uses TigerVNC, Openbox and LXPanel.
- The upstream install ping is off by default. This fork has no published release.
  Use this checkout for setup and keep Ubuntu release files off Fedora machines.

## Known catches

Check the [VM install runs](https://github.com/EinarElen/t3os/actions/workflows/vm-install.yml)
before trying a PC. The VM uses Ethernet and throwaway keys. It does not cover Wi-Fi,
real firmware, Tailscale sign-in or account pairing.

If setup stalls, check the installer console or run
`sudo journalctl -u t3os-firstboot -b` on the installed machine. Individual step logs
are in `/var/lib/t3os/`. For a network problem, try Ethernet and check `nmcli device`.
For a kernel regression, select a previous Fedora kernel in GRUB if available.
See [daily use](docs/daily-use.md) for SSH, remote screens and updates.

## License

See [LICENSE](LICENSE). Fedora and third-party tools have their own licenses.
This community fork is independent of the Fedora Project and upstream t3os.
