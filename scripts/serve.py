"""Run one LuoXun ASGI worker on loopback or a trusted private IPv4 address."""
import argparse
import os
from datetime import datetime, timedelta, timezone
from getpass import getpass
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path

import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization as ser
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from cryptography.x509.verification import PolicyBuilder, Store

SERVER = Path(__file__).resolve().parents[1] / 'server'
PRIVATE = tuple(map(IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))


def lan_address(value):
    ip = IPv4Address(value)
    if not any(ip in network for network in PRIVATE):
        raise argparse.ArgumentTypeError('请指定本机的 RFC 1918 局域网 IPv4 地址')
    return ip


def save(path, data):
    with path.open('xb') as f:
        f.write(data)


def issue(name, key, ca=None, signer=None, ip=None):
    now = datetime.now(timezone.utc)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    root = ca is None
    cert = (x509.CertificateBuilder()
            .subject_name(subject).issuer_name(subject if root else ca.subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=1825) if root else
                             min(ca.not_valid_after_utc, now + timedelta(days=180)))
            .add_extension(x509.BasicConstraints(root, 0 if root else None), critical=True)
            .add_extension(x509.KeyUsage(not root, False, False, False, False,
                                         root, root, False, False), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False))
    if not root:
        cert = (cert.add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip)]), False)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca.public_key()), False))
    return cert.sign(key if root else signer, hashes.SHA256())


def tls_files(directory, ip):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    ca_file, ca_key = directory / 'ca.crt', directory / 'ca.key'
    cert_file, key_file = directory / f'{ip}.pem', directory / f'{ip}.key'
    signer = None
    if not any(directory.iterdir()):
        password = getpass('新建 CA 私钥口令（至少 12 位）：')
        if len(password) < 12 or getpass('再次输入口令：') != password:
            raise SystemExit('口令过短或不一致，未创建证书。')
        signer = ec.generate_private_key(ec.SECP256R1())
        ca = issue('LuoXun Local CA', signer)
        save(ca_key, signer.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8,
                                           ser.BestAvailableEncryption(password.encode())))
        save(ca_file, ca.public_bytes(ser.Encoding.DER))
    else:
        ca = x509.load_der_x509_certificate(ca_file.read_bytes())
    if not ca.not_valid_before_utc <= datetime.now(timezone.utc) < ca.not_valid_after_utc:
        raise SystemExit('CA 不在有效期内，请检查系统时间或更换 CA。')
    if not cert_file.exists() and not key_file.exists():
        if signer is None:
            signer = ser.load_pem_private_key(ca_key.read_bytes(), getpass('CA 私钥口令：').encode())
            if signer.public_key() != ca.public_key():
                raise SystemExit('CA 证书与私钥不匹配。')
        key = ec.generate_private_key(ec.SECP256R1())
        cert = issue(str(ip), key, ca, signer, ip)
        save(key_file, key.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()))
        save(cert_file, cert.public_bytes(ser.Encoding.PEM))
    cert = x509.load_pem_x509_certificate(cert_file.read_bytes())
    verifier = PolicyBuilder().store(Store([ca])).build_server_verifier(x509.IPAddress(ip))
    verifier.verify(cert, [])
    if ser.load_pem_private_key(key_file.read_bytes(), None).public_key() != cert.public_key():
        raise SystemExit('服务证书与私钥不匹配。')
    print(f'仅分发 {ca_file}\nSHA-256: {ca.fingerprint(hashes.SHA256()).hex().upper()}')
    return {'ssl_certfile': str(cert_file), 'ssl_keyfile': str(key_file)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lan', type=lan_address, metavar='IP', help='使用 HTTPS，仅监听本机指定的私网 IPv4')
    parser.add_argument('--port', type=int, default=8000)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error('端口须在 1–65535 之间')
    host = str(args.lan or '127.0.0.1')
    os.environ['LAN_HOSTS'] = host
    tls = {}
    if args.lan:
        try:
            tls = tls_files(SERVER / 'var/tls', args.lan)
        except (OSError, ValueError, x509.verification.VerificationError) as exc:
            parser.error(f'TLS 初始化失败，请检查证书、有效期和口令：{exc}')
    print(f"服务地址：{'https' if tls else 'http'}://{host}:{args.port}")
    uvicorn.run('config.asgi:application', app_dir=str(SERVER), host=host, port=args.port,
                workers=1, lifespan='off', proxy_headers=False, **tls)


if __name__ == '__main__':
    main()
