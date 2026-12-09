using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Serialization;

var now = DateTimeOffset.FromUnixTimeSeconds(1_800_000_000);
using var issuer = ECDsa.Create(ECCurve.NamedCurves.nistP256);
using var verifier = ECDsa.Create();
verifier.ImportSubjectPublicKeyInfo(issuer.ExportSubjectPublicKeyInfo(), out _);

var receipt = new Receipt("synthetic-turn-01", "service-desk-demo", now.AddMinutes(5).ToUnixTimeSeconds());
var issued = Receipts.Issue(receipt, issuer);
Check("valid receipt", Receipts.Verify(issued, verifier, "service-desk-demo", now) == receipt);
Check("audience restriction", Receipts.Verify(issued, verifier, "another-audience", now) is null);
Check("expiry boundary", Receipts.Verify(issued, verifier, "service-desk-demo", now.AddMinutes(5)) is null);

using var unrelated = ECDsa.Create(ECCurve.NamedCurves.nistP256);
Check("trusted key boundary", Receipts.Verify(issued, unrelated, "service-desk-demo", now) is null);
Check("malformed input", Receipts.Verify("invalid", verifier, "service-desk-demo", now) is null);
Console.WriteLine("5 receipt checks passed.");

static void Check(string label, bool passed)
{
    if (!passed) throw new InvalidOperationException($"Failed: {label}");
    Console.WriteLine($"PASS {label}");
}

internal record Receipt(
    [property: JsonPropertyName("id")] string Id,
    [property: JsonPropertyName("audience")] string Audience,
    [property: JsonPropertyName("expires")] long Expires);

internal static class Receipts
{
    public static string Issue(Receipt receipt, ECDsa signingKey)
    {
        byte[] payload = JsonSerializer.SerializeToUtf8Bytes(receipt);
        byte[] signature = signingKey.SignData(payload, HashAlgorithmName.SHA256);
        return Convert.ToBase64String(payload) + "." + Convert.ToBase64String(signature);
    }

    public static Receipt? Verify(string token, ECDsa trustedKey, string audience, DateTimeOffset now)
    {
        if (token.Length > 2048) return null;
        string[] parts = token.Split('.');
        if (parts.Length != 2) return null;

        try
        {
            byte[] payload = Convert.FromBase64String(parts[0]);
            byte[] signature = Convert.FromBase64String(parts[1]);
            if (!trustedKey.VerifyData(payload, signature, HashAlgorithmName.SHA256)) return null;

            var receipt = JsonSerializer.Deserialize<Receipt>(payload);
            return receipt is not null && !string.IsNullOrWhiteSpace(receipt.Id) &&
                   receipt.Audience == audience && receipt.Expires > now.ToUnixTimeSeconds()
                ? receipt
                : null;
        }
        catch (Exception error) when (error is FormatException or JsonException or CryptographicException)
        {
            return null;
        }
    }
}