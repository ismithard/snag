"""Readable one-off passwords, e.g. 'maple-denim-thrift-4821'."""
import secrets

WORDS = """amber anchor apron badge basket beacon birch bobbin brass bronze button canvas cedar chalk
cobalt copper corduroy cotton crimson denim drift ember fable fennel flannel garnet ginger harbor
hazel indigo ivory jasper juniper kettle khaki linen maple marble meadow mohair moss nickel oak
ochre olive pebble pewter pine plaid quartz rivet russet saddle sage satin sepia slate spruce suede
tartan thistle thrift timber tweed velvet walnut willow wool""".split()


def make_password() -> str:
    return "-".join(secrets.choice(WORDS) for _ in range(3)) + "-" + str(secrets.randbelow(9000) + 1000)
