from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ['https://www.googleapis.com/auth/drive.file']

flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)

# AQUI: adicionado prompt='consent' e access_type='offline'
creds = flow.run_local_server(port=0, prompt='consent', access_type='offline')

print(f"refresh_token: {creds.refresh_token}")
print(f"client_id: {creds.client_id}")
print(f"client_secret: {creds.client_secret}")