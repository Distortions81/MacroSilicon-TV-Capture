// Build and install with ./install.sh
#include <libusb.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

static volatile sig_atomic_t stop;
static int pending, failed;
static unsigned long frames;
static void finish(int sig) {
  (void)sig;
  stop = 1;
}

// Read UVC payloads at the device's power-on format, without SET_CUR.
static void receive(struct libusb_transfer *t) {
  pending--;
  if (t->status != LIBUSB_TRANSFER_COMPLETED) {
    failed = stop = 1;
    return;
  }
  for (int i = 0; i < t->num_iso_packets && !stop; ++i) {
    struct libusb_iso_packet_descriptor *d = t->iso_packet_desc + i;
    unsigned n = d->actual_length;
    if (d->status || n < 2)
      continue;
    unsigned char *p = libusb_get_iso_packet_buffer_simple(t, i);
    if (p[0] < 2 || p[0] > n || (p[1] & 0x40))
      continue;
    if (n > p[0] && fwrite(p + p[0], 1, n - p[0], stdout) != n - p[0])
      stop = 1;
    if (p[1] & 2) {
      frames++;
      if (fflush(stdout))
        stop = 1;
    }
  }
  if (!stop) {
    if (!libusb_submit_transfer(t))
      pending++;
    else
      failed = stop = 1;
  }
}

int main(int argc, char **argv) {
  if (argc != 3 || libusb_init(NULL))
    return 1;
  signal(SIGPIPE, SIG_IGN);
  signal(SIGINT, finish);
  signal(SIGTERM, finish);
  signal(SIGHUP, finish);
  libusb_device **list, *dev = NULL;
  libusb_device_handle *h = NULL;
  ssize_t size = libusb_get_device_list(NULL, &list);
  for (ssize_t i = 0; i < size; ++i) {
    struct libusb_device_descriptor d;
    if (libusb_get_bus_number(list[i]) == atoi(argv[1]) &&
        libusb_get_device_address(list[i]) == atoi(argv[2]) &&
        !libusb_get_device_descriptor(list[i], &d) && d.idVendor == 0x534d &&
        d.idProduct == 0x0021)
      dev = list[i];
  }
  if (!dev || libusb_open(dev, &h)) {
    fprintf(stderr, "Cannot open MacroSilicon USB device.\n");
    return 1;
  }
  int detached = 0, claimed = 0, active = 0, rc = 0;
  struct libusb_transfer *pool[8] = {0};
  if (libusb_kernel_driver_active(h, 0) == 1) {
    if ((rc = libusb_detach_kernel_driver(h, 0)))
      goto cleanup;
    detached = 1;
  }
  if ((rc = libusb_claim_interface(h, 1)))
    goto cleanup;
  claimed = 1;
  if ((rc = libusb_set_interface_alt_setting(h, 1, 1)))
    goto cleanup;
  active = 1;
  for (int i = 0; i < 8; ++i) {
    struct libusb_transfer *t = pool[i] = libusb_alloc_transfer(32);
    if (!t) {
      failed = stop = 1;
      break;
    }
    unsigned char *buf = malloc(3072 * 32);
    if (!buf) {
      failed = stop = 1;
      break;
    }
    libusb_fill_iso_transfer(t, h, 0x83, buf, 3072 * 32, 32, receive, NULL,
                             2000);
    libusb_set_iso_packet_lengths(t, 3072);
    t->flags |= LIBUSB_TRANSFER_FREE_BUFFER;
    if ((rc = libusb_submit_transfer(t))) {
      stop = 1;
      break;
    }
    pending++;
  }
  time_t last = time(NULL);
  unsigned long seen = 0;
  while (pending) {
    struct timeval tv = {0, 200000};
    libusb_handle_events_timeout(NULL, &tv);
    if (seen != frames) {
      seen = frames;
      last = time(NULL);
    }
    if (time(NULL) - last > 5)
      failed = stop = 1;
  }
cleanup:
  for (int i = 0; i < 8; ++i)
    if (pool[i])
      libusb_free_transfer(pool[i]);
  if (active)
    libusb_set_interface_alt_setting(h, 1, 0);
  if (claimed)
    libusb_release_interface(h, 1);
  if ((detached || active) && libusb_attach_kernel_driver(h, 0))
    fprintf(stderr, "Replug the grabber to restore the kernel driver.\n");
  if (rc)
    fprintf(stderr, "USB: %s\n", libusb_error_name(rc));
  if (failed)
    fprintf(stderr, "USB stream interrupted.\n");
  libusb_close(h);
  libusb_free_device_list(list, 1);
  libusb_exit(NULL);
  return failed || rc;
}
