
from courier_client.client import FastShipClient

client = FastShipClient.from_env()

print(client.session.headers["User-Agent"])
print(client.authorization_display)

response = client.get(
    "/get",
    params = {
        "name" : "Manthan"
    }
)
print("Status Code:", response.status_code)
print("Response JSON:", response.json())


print(client)

client.close()
