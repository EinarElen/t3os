#!/bin/sh
# Anaconda runs this outside the installed system.
set -eu
umask 022 # cp must keep the modes that build.sh set
src=/run/install/repo/t3os
sh "$src/screen.sh" step 3 || true
t=/mnt/sysroot

. "$src/settings"
user=$T3OS_USER
cp -R "$src/root/." "$t/"
install -D -m 644 "$src/settings" "$t/etc/t3os/settings"
# Agents are root on their own box.
install -d -m 750 "$t/etc/sudoers.d"
echo "$user ALL=(ALL) NOPASSWD:ALL" >"$t/etc/sudoers.d/90-t3os"
chmod 440 "$t/etc/sudoers.d/90-t3os"
install -D -m 644 "$src/build-id" "$t/etc/t3os/build-id"
# What the box was installed from. Each update adds a line.
install -D -m 644 "$src/history.jsonl" "$t/var/lib/t3os/history.jsonl"
if [ -s "$src/tailscale-authkey" ]; then
  install -D -m 600 "$src/tailscale-authkey" "$t/etc/t3os/tailscale-authkey"
  install -D -m 644 "$src/tailscale-tags" "$t/etc/t3os/tailscale-tags"
fi

install -d -m 700 "$t/home/$user/.ssh"
install -m 600 "$src/authorized_keys" "$t/home/$user/.ssh/authorized_keys"
chroot "$t" usermod -aG systemd-journal -c "$(cat "$src/realname")" "$user"
chroot "$t" chown -R "$user:$user" "/home/$user/.ssh"

# The build's SSH host key, the only one sshd offers (00-t3os.conf), so the
# setup machine knows the box before it boots.
rm -f "$t"/etc/ssh/ssh_host_*
install -m 600 "$src/ssh_host_ed25519_key" "$t/etc/ssh/ssh_host_ed25519_key"
install -m 644 "$src/ssh_host_ed25519_key.pub" "$t/etc/ssh/ssh_host_ed25519_key.pub"

if [ -s "$src/wifi.yaml" ]; then
  install -D -m 600 "$src/wifi.yaml" "$t/etc/t3os/wifi.yaml"
  chroot "$t" /usr/local/sbin/t3os-wifi
fi
cat "$t/etc/chrony/sources.d/t3os-cloudflare.sources" >>"$t/etc/chrony.conf"
chroot "$t" systemctl enable t3os-firstboot.service hw-watchdog-load.service net-watchdog.timer \
  cpu-performance.service t3os-kernel-check.service t3os-firewall.service t3os-vm-power-key.service
chroot "$t" systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target \
  suspend-then-hibernate.target tmp.mount firewalld.service
chroot "$t" /usr/local/lib/t3os/console "first boot pending"
mkdir -p "$t/etc/motd.d"
chroot "$t" /etc/update-motd.d/01-t3os >"$t/etc/motd.d/01-t3os"
chroot "$t" restorecon -RF /etc /usr/local "/home/$user" /var/lib/t3os
sh "$src/screen.sh" step 4 || true
