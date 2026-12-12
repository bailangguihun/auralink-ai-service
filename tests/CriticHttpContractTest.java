import static org.junit.jupiter.api.Assertions.*;

import com.auralink.config.CriticClientConfiguration;
import com.auralink.config.properties.CriticProperties;
import com.auralink.critic.provider.CriticEvaluationProvider;
import com.auralink.critic.provider.CriticProviderException;
import com.auralink.critic.provider.PythonCriticProvider;
import com.auralink.critic.service.CriticResponseValidator;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.nio.file.Path;
import org.junit.jupiter.api.Test;
import org.springframework.core.io.FileSystemResource;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientResponseException;

/** Runs only in the temporary Core source copy created by critic_http.py. */
class CriticHttpContractTest {
    @Test
    void verifySequentialReportsOverHttp() throws Exception {
        var properties = new CriticProperties();
        properties.setEnabled(true);
        properties.setInternalToken("test-internal-token");
        properties.setModelIdentity("stub");
        properties.setServiceUrl("http://127.0.0.1:" + System.getenv("TEST_CRITIC_PORT"));
        var client = new CriticClientConfiguration().criticRestClient(RestClient.builder(), properties);
        var provider = new PythonCriticProvider(client, properties);
        var mapper = new ObjectMapper();
        var canonicalReports = mapper.createObjectNode();
        var validator = new CriticResponseValidator(mapper);
        var image = new FileSystemResource("input.png");
        var fixture = Path.of("src/test/resources/critic-report-v1.json");
        for (var sample : mapper.readTree(fixture.toFile()).required("cases")) {
            String id = sample.required("id").asText();
            String profile = sample.required("profile").asText();
            var legacy = sample.required("result");
            var request = new CriticEvaluationProvider.Request(profile, id, image);
            if (sample.required("accepted").asBoolean()) {
                assertEquals(legacy, mapper.readTree(validator.canonicalize(legacy, profile)), id);
                var response = provider.evaluate(request);
                var result = mapper.readTree(validator.canonicalize(response, profile));
                assertEquals(response, result, id);
                for (String key : new String[]{"profile", "model", "rounds", "partial", "scoring_used"}) {
                    assertEquals(legacy.required("meta").required(key), result.required("meta").required(key), id + " " + key);
                }
                assertEquals(sample.at("/result/report"), result.required("report"), id);
                assertEquals(sample.at("/result/expert_assessments"), result.required("expert_assessments"), id);
                canonicalReports.set(id, result);
                System.out.println(id + " accepted");
            } else {
                var invalid = assertThrows(CriticProviderException.class,
                    () -> validator.canonicalize(legacy, profile), id);
                assertEquals(CriticProviderException.Failure.INVALID_RESPONSE, invalid.failure(), id);
                var error = assertThrows(CriticProviderException.class, () -> provider.evaluate(request), id);
                var http = assertInstanceOf(RestClientResponseException.class, error.getCause(), id);
                assertEquals(502, http.getStatusCode().value(), id);
                assertEquals("INVALID_RESPONSE", http.getResponseHeaders().getFirst("X-Auralink-Critic-Error"), id);
                assertEquals(CriticProviderException.Failure.INVALID_RESPONSE, error.failure(), id);
                System.out.println(id + " HTTP 502 -> INVALID_RESPONSE");
            }
        }
        assertEquals(4, canonicalReports.size());
        mapper.writeValue(Path.of("canonical.json").toFile(), canonicalReports);
    }
}
