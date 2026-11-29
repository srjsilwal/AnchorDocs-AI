import socket

# Or your pooler host: aws-0-...pooler.supabase.com
host = "aws-1-ap-northeast-2.pooler.supabase.com"
try:
    ip = socket.gethostbyname(host)
    print(f"✅ Success! Resolved {host} to IP: {ip}")
except socket.gaierror as e:
    print(f"❌ Failed to resolve host: {e}")
    print("-> This confirms a local network, VPN, or Firewall issue.")
