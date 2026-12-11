using System;
using System.Net;
using System.Threading.Tasks;
using MQTTnet;
using MQTTnet.Client;
using MQTTnet.Server;
using NUnit.Framework;

namespace FestPulse.Sim.Tests
{
    // Proves MQTTnet 4.x loads and round-trips a message inside Unity's runtime.
    // Uses MQTTnet's in-process broker on a spare port, so no Docker or Mosquitto is needed.
    public class MqttSmokeTests
    {
        const int Port = 18830; // 1883 is reserved for Mosquitto (docs/architecture.md section 14)
        const string Topic = "fp/test/ping";
        const string Payload = "{\"v\":1,\"ts\":0}";
        static readonly TimeSpan Timeout = TimeSpan.FromSeconds(5);

        [Test]
        public void ClientPublishesAndReceivesThroughInProcessBroker()
        {
            // Run off the main thread so awaits never wait on Unity's synchronization context.
            var received = Task.Run(RoundTripAsync).GetAwaiter().GetResult();
            Assert.AreEqual(Payload, received);
        }

        static async Task<string> RoundTripAsync()
        {
            var factory = new MqttFactory();
            var serverOptions = new MqttServerOptionsBuilder()
                .WithDefaultEndpoint()
                .WithDefaultEndpointPort(Port)
                .WithDefaultEndpointBoundIPAddress(IPAddress.Loopback) // loopback only: no firewall prompt
                .WithDefaultEndpointBoundIPV6Address(IPAddress.IPv6Loopback)
                .Build();

            using var server = factory.CreateMqttServer(serverOptions);
            await server.StartAsync();
            try
            {
                using var client = factory.CreateMqttClient();
                var message = new TaskCompletionSource<string>();
                client.ApplicationMessageReceivedAsync += e =>
                {
                    message.TrySetResult(e.ApplicationMessage.ConvertPayloadToString());
                    return Task.CompletedTask;
                };

                var clientOptions = new MqttClientOptionsBuilder()
                    .WithTcpServer("127.0.0.1", Port)
                    .WithClientId("fp-sim-smoke-test")
                    .Build();
                await client.ConnectAsync(clientOptions);

                var subscribeOptions = factory.CreateSubscribeOptionsBuilder()
                    .WithTopicFilter(f => f.WithTopic(Topic))
                    .Build();
                await client.SubscribeAsync(subscribeOptions);

                var publish = new MqttApplicationMessageBuilder()
                    .WithTopic(Topic)
                    .WithPayload(Payload)
                    .Build();
                await client.PublishAsync(publish);

                var finished = await Task.WhenAny(message.Task, Task.Delay(Timeout));
                await client.DisconnectAsync();
                if (finished != message.Task)
                    throw new TimeoutException($"No message on {Topic} within {Timeout.TotalSeconds} s");
                return message.Task.Result;
            }
            finally
            {
                await server.StopAsync();
            }
        }
    }
}
