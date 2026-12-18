import sys

from shop.checkout import checkout


def main(argv):
    total_cents, code = int(argv[1]), argv[2]
    print(checkout(total_cents, code))


if __name__ == "__main__":
    main(sys.argv)
